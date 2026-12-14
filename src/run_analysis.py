"""Leakage-aware reproduction of EBM-guided interaction feature discovery.

The experiment compares three feature workflows using identical, source-grouped
out-of-fold evaluations:

1. No explicit interaction features.
2. Interactions discovered once from the complete dataset (the potentially
   optimistic workflow described in the supplied paper).
3. Interactions rediscovered inside each training fold (the leakage-safe
   treatment).

The model used for prediction is XGBoost. EBM is used only for interaction
discovery, matching the two-stage role of the supplied study.
"""

from __future__ import division, print_function

import argparse
import json
import os
import random
import sys
import time
from collections import Counter, OrderedDict

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from xgboost import XGBRegressor


FEATURES = [
    "quality",
    "q_kW_m2",
    "G_kg_m2s",
    "Dh_mm",
    "T_sat_K",
    "P_sat_Pa",
]
# Human-readable labels are used only in saved interaction tables and figures.
FEATURE_LABELS = {
    "quality": "Vapor quality",
    "q_kW_m2": "Heat flux",
    "G_kg_m2s": "Mass flux",
    "Dh_mm": "Hydraulic diameter",
    "T_sat_K": "Saturation temperature",
    "P_sat_Pa": "Saturation pressure",
}
TARGET = "h_W_m2K"
# A source group represents one supplied experimental sheet. Holding out a
# complete group prevents related observations from appearing in both training
# and test data.
GROUP = "source_sheet"
SEED = 20261205


def set_seed(seed):
    """Make data ordering and model randomness reproducible."""
    random.seed(seed)
    np.random.seed(seed)
    os.environ["PYTHONHASHSEED"] = str(seed)


def make_group_folds(frame, n_splits, seed):
    """Create balanced folds while keeping every source group intact.

    The largest source groups are assigned first to the currently smallest
    fold. This reduces fold-size imbalance without leaking observations from a
    source into more than one fold.
    """
    if n_splits < 2:
        raise ValueError("At least two folds are required.")
    rng = np.random.RandomState(seed)
    groups = list(pd.unique(frame[GROUP]))
    rng.shuffle(groups)
    counts = frame[GROUP].value_counts()

    # Put the largest source groups first and assign each complete group to the
    # currently lightest fold. Random shuffling only breaks equal-size ties.
    groups = sorted(groups, key=lambda value: (-int(counts[value]), value))
    fold_groups = [[] for _ in range(n_splits)]
    fold_sizes = [0] * n_splits

    for group in groups:
        candidates = list(range(n_splits))
        rng.shuffle(candidates)
        fold_id = min(candidates, key=lambda value: (fold_sizes[value], value))
        fold_groups[fold_id].append(group)
        fold_sizes[fold_id] += int(counts[group])

    if any(not value for value in fold_groups):
        raise RuntimeError("At least one generated fold has no source group.")

    return fold_groups


def add_interaction_features(frame, pair_indices):
    """Append the selected products xi*xj to a copy of the input table."""
    result = frame.copy()
    for first, second in pair_indices:
        name = interaction_name(first, second)
        result[name] = result[FEATURES[first]].values * result[FEATURES[second]].values
    return result


def interaction_name(first, second):
    return "{}__x__{}".format(FEATURES[first], FEATURES[second])


def discover_interactions(train_x, train_y_log, max_interactions, seed):
    """Extract EBM's highest-ranked pairwise interactions.

    The function receives only the supplied training partition. In the
    leakage-safe workflow, callers therefore refit it separately inside every
    outer training fold.
    """
    from interpret.glassbox import ExplainableBoostingRegressor

    ebm = ExplainableBoostingRegressor(
        feature_names=FEATURES,
        interactions=max_interactions,
        max_bins=128,
        outer_bags=1,
        inner_bags=0,
        random_state=seed,
        n_jobs=1,
    )
    ebm.fit(train_x, train_y_log)

    pairs = []
    paired_importances = []
    for group, importance in zip(ebm.feature_groups_, ebm.feature_importances_):
        if isinstance(group, tuple) and len(group) == 2:
            pair = tuple(int(value) for value in group)
            pairs.append(pair)
            paired_importances.append(float(importance))

    ordered = [
        pair
        for pair, _ in sorted(
            zip(pairs, paired_importances), key=lambda item: item[1], reverse=True
        )
    ][:max_interactions]

    discovered = [
        {
            "interaction": interaction_name(pair[0], pair[1]),
            "feature_1": FEATURE_LABELS[FEATURES[pair[0]]],
            "feature_2": FEATURE_LABELS[FEATURES[pair[1]]],
            "importance": importance,
        }
        for pair, importance in zip(pairs, paired_importances)
    ]
    discovered.sort(key=lambda item: item["importance"], reverse=True)
    return ordered, discovered


def fit_predict_xgboost(train_x, train_y_log, test_x, seed):
    """Fit the common XGBoost reference model and return predictions on HTC scale."""
    model = XGBRegressor(
        n_estimators=600,
        learning_rate=0.045,
        max_depth=6,
        min_child_weight=2,
        subsample=0.85,
        colsample_bytree=0.85,
        reg_alpha=0.01,
        reg_lambda=1.0,
        objective="reg:squarederror",
        tree_method="hist",
        n_jobs=4,
        random_state=seed,
        verbosity=0,
    )
    model.fit(train_x, train_y_log, verbose=False)
    prediction_log = model.predict(test_x)
    return np.exp(prediction_log), model


def calculate_metrics(actual, predicted):
    """Calculate absolute, relative and tolerance-band regression metrics."""
    actual = np.asarray(actual, dtype=float)
    predicted = np.asarray(predicted, dtype=float)
    residual = predicted - actual
    absolute_error = np.abs(residual)
    relative_error = absolute_error / actual
    return {
        "n": int(actual.size),
        "mape_pct": float(relative_error.mean() * 100.0),
        "mae": float(absolute_error.mean()),
        "rmse": float(np.sqrt(mean_squared_error(actual, predicted))),
        "r2": float(r2_score(actual, predicted)),
        "within_10_pct": float((relative_error <= 0.10).mean() * 100.0),
        "within_20_pct": float((relative_error <= 0.20).mean() * 100.0),
    }


def cluster_bootstrap_difference(
    actual,
    prediction_a,
    prediction_b,
    groups,
    n_bootstrap=1000,
    seed=SEED,
):
    """Estimate a paired MAPE difference with a source-cluster bootstrap.

    Entire experimental sources are resampled because observations from the
    same source are not independent. The returned interval therefore reflects
    between-source uncertainty rather than treating every row as independent.
    """
    rng = np.random.RandomState(seed)
    frame = pd.DataFrame(
        {
            "actual": np.asarray(actual, dtype=float),
            "a": np.asarray(prediction_a, dtype=float),
            "b": np.asarray(prediction_b, dtype=float),
            "group": np.asarray(groups),
        }
    )
    indices_by_group = {
        group: np.asarray(index_values, dtype=int)
        for group, index_values in frame.groupby("group").indices.items()
    }
    group_names = list(indices_by_group.keys())
    differences = []

    for _ in range(n_bootstrap):
        sampled_groups = rng.choice(group_names, size=len(group_names), replace=True)
        indices = np.concatenate([indices_by_group[group] for group in sampled_groups])
        sample = frame.iloc[indices]
        mape_a = np.mean(np.abs(sample["a"] - sample["actual"]) / sample["actual"]) * 100.0
        mape_b = np.mean(np.abs(sample["b"] - sample["actual"]) / sample["actual"]) * 100.0
        differences.append(float(mape_a - mape_b))

    return {
        "estimate_mape_difference": float(
            calculate_metrics(actual, prediction_a)["mape_pct"]
            - calculate_metrics(actual, prediction_b)["mape_pct"]
        ),
        "ci_95_low": float(np.quantile(differences, 0.025)),
        "ci_95_high": float(np.quantile(differences, 0.975)),
        "bootstrap_samples": int(n_bootstrap),
        "positive_share": float(np.mean(np.asarray(differences) > 0.0)),
    }


def build_quality_metrics(actual, predictions, quality):
    """Measure error in fixed vapor-quality intervals for every workflow."""
    bins = [0.0, 0.2, 0.4, 0.6, 0.8, 1.000001]
    labels = ["0-0.2", "0.2-0.4", "0.4-0.6", "0.6-0.8", "0.8-1.0"]
    quality_bin = pd.cut(
        quality,
        bins=bins,
        labels=labels,
        right=False,
        include_lowest=True,
    )
    rows = []
    for method, predicted in predictions.items():
        for label in labels:
            mask = quality_bin == label
            if not np.any(mask):
                continue
            metrics = calculate_metrics(np.asarray(actual)[mask], np.asarray(predicted)[mask])
            metrics.update({"method": method, "quality_bin": label})
            rows.append(metrics)
    return pd.DataFrame(rows)


def draw_figures(frame, metrics_frame, quality_frame, frequency, output_dir):
    """Create the comparison, quality-risk, stability and parity figures."""
    os.makedirs(output_dir, exist_ok=True)
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 9,
            "axes.spines.top": False,
            "axes.spines.right": False,
        }
    )

    order = [
        "No explicit interactions",
        "Full-data discovery",
        "Training-fold discovery",
    ]
    colors = ["#8C8C8C", "#C95B45", "#2F6B76"]

    fig, ax = plt.subplots(figsize=(7.0, 3.2))
    values = metrics_frame.set_index("method").loc[order, "mape_pct"].values
    bars = ax.bar(order, values, color=colors, width=0.68)
    for bar, value in zip(bars, values):
        ax.text(
            bar.get_x() + bar.get_width() / 2.0,
            value + 0.35,
            "{:.2f}%".format(value),
            ha="center",
            va="bottom",
            fontsize=8,
        )
    ax.set_ylabel("MAPE (%)")
    ax.set_ylim(0, max(values) * 1.22)
    ax.set_title("Out-of-fold prediction error by interaction workflow", loc="left")
    ax.tick_params(axis="x", rotation=12)
    fig.tight_layout()
    fig.savefig(os.path.join(output_dir, "mape_comparison.png"), dpi=300)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(7.0, 3.6))
    for method, color in zip(order, colors):
        subset = quality_frame[quality_frame["method"] == method]
        ax.plot(
            subset["quality_bin"],
            subset["mape_pct"],
            marker="o",
            linewidth=1.7,
            markersize=5,
            label=method,
            color=color,
        )
    ax.set_xlabel("Vapor-quality interval")
    ax.set_ylabel("MAPE (%)")
    ax.set_title("Error across the vapor-quality range", loc="left")
    ax.legend(frameon=False, fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(output_dir, "quality_error.png"), dpi=300)
    plt.close(fig)

    if frequency:
        names = list(frequency.keys())
        counts = [frequency[name] for name in names]
        pairs = names
        fig, ax = plt.subplots(figsize=(7.0, 3.8))
        y_positions = np.arange(len(names))
        ax.barh(y_positions, counts, color="#2F6B76", alpha=0.9)
        ax.set_yticks(y_positions)
        ax.set_yticklabels(pairs)
        ax.invert_yaxis()
        ax.set_xlabel("Number of training folds selecting the interaction")
        ax.set_title("Stability of training-fold interaction discovery", loc="left")
        fig.tight_layout()
        fig.savefig(os.path.join(output_dir, "interaction_frequency.png"), dpi=300)
        plt.close(fig)

    fig, ax = plt.subplots(figsize=(4.6, 4.2))
    ax.scatter(
        frame[TARGET],
        frame["Training-fold discovery"],
        s=5,
        alpha=0.25,
        color="#2F6B76",
        edgecolors="none",
    )
    lower = min(frame[TARGET].min(), frame["Training-fold discovery"].min())
    upper = max(frame[TARGET].max(), frame["Training-fold discovery"].max())
    ax.plot([lower, upper], [lower, upper], color="#222222", linewidth=1.0)
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("Experimental h [W/(m2 K)]")
    ax.set_ylabel("Predicted h [W/(m2 K)]")
    ax.set_title("Leakage-safe parity plot", loc="left")
    fig.tight_layout()
    fig.savefig(os.path.join(output_dir, "parity_plot.png"), dpi=300)
    plt.close(fig)


def run(args):
    """Run all comparisons for one random seed and save auditable outputs."""
    started = time.time()
    set_seed(args.seed)
    os.makedirs(args.output_dir, exist_ok=True)
    figure_dir = os.path.join(args.output_dir, "figures")
    os.makedirs(figure_dir, exist_ok=True)

    # The workbook stores a short preface on its first row; the actual variable
    # names begin on the second row.
    data = pd.read_excel(args.data, sheet_name="All_Data", header=1)
    required = FEATURES + [TARGET, GROUP, "refrigerant"]
    missing_columns = [column for column in required if column not in data.columns]
    if missing_columns:
        raise ValueError("Missing required columns: {}".format(missing_columns))

    data = data.dropna(subset=required).copy()
    if args.quick:
        selected_groups = list(pd.unique(data[GROUP]))[:8]
        data = data[data[GROUP].isin(selected_groups)].copy()
    data.reset_index(drop=True, inplace=True)

    folds = make_group_folds(data, args.folds, args.seed)
    feature_frame = data[FEATURES].copy()
    target = data[TARGET].values.astype(float)
    # HTC is positive and right-skewed, so models are fitted on log(HTC) and
    # predictions are transformed back before calculating original-unit errors.
    target_log = np.log(target)

    # This intentionally uses all records to benchmark the potentially
    # optimistic feature-discovery workflow reported in the source study.
    full_pairs, full_discovered = discover_interactions(
        feature_frame,
        target_log,
        args.max_interactions,
        args.seed,
    )

    print("Full-data interactions:")
    for item in full_discovered:
        print(
            "  {:.6f}  {} x {}".format(
                item["importance"], item["feature_1"], item["feature_2"]
            )
        )
    print("Full-data pairs: {}".format(
        [interaction_name(first, second) for first, second in full_pairs]
    ))

    # Every test row receives an out-of-fold prediction from each workflow.
    prediction_sets = {
        "No explicit interactions": np.full(len(data), np.nan),
        "Full-data discovery": np.full(len(data), np.nan),
        "Training-fold discovery": np.full(len(data), np.nan),
    }
    fold_rows = []
    discovery_rows = []
    selected_counter = Counter()

    for fold_id, test_groups in enumerate(folds):
        test_mask = data[GROUP].isin(test_groups).values
        train_mask = ~test_mask
        train_x = feature_frame.loc[train_mask].copy()
        test_x = feature_frame.loc[test_mask].copy()
        train_y_log = target_log[train_mask]

        print(
            "Fold {}: train={}, test={}, test sources={}".format(
                fold_id + 1,
                int(train_mask.sum()),
                int(test_mask.sum()),
                len(test_groups),
            )
        )

        # Reference workflow: the model receives only the six physical inputs.
        no_interaction_prediction, _ = fit_predict_xgboost(
            train_x,
            train_y_log,
            test_x,
            args.seed + fold_id,
        )
        prediction_sets["No explicit interactions"][test_mask] = no_interaction_prediction

        # Reproduction workflow: interactions were discovered before the split.
        full_train_x = add_interaction_features(train_x, full_pairs)
        full_test_x = add_interaction_features(test_x, full_pairs)
        full_prediction, _ = fit_predict_xgboost(
            full_train_x,
            train_y_log,
            full_test_x,
            args.seed + fold_id,
        )
        prediction_sets["Full-data discovery"][test_mask] = full_prediction

        # Leakage-safe workflow: interactions are learned from this training
        # partition only and are never selected from the outer test rows.
        fold_pairs, fold_discovered = discover_interactions(
            train_x,
            train_y_log,
            args.max_interactions,
            args.seed + fold_id,
        )
        fold_names = [interaction_name(first, second) for first, second in fold_pairs]
        selected_counter.update(fold_names)
        for rank, item in enumerate(fold_discovered, start=1):
            discovery_rows.append(
                OrderedDict(
                    [
                        ("fold", fold_id + 1),
                        ("rank", rank),
                        ("interaction", item["interaction"]),
                        ("feature_1", item["feature_1"]),
                        ("feature_2", item["feature_2"]),
                        ("importance", item["importance"]),
                    ]
                )
            )

        fold_train_x = add_interaction_features(train_x, fold_pairs)
        fold_test_x = add_interaction_features(test_x, fold_pairs)
        fold_prediction, _ = fit_predict_xgboost(
            fold_train_x,
            train_y_log,
            fold_test_x,
            args.seed + fold_id,
        )
        prediction_sets["Training-fold discovery"][test_mask] = fold_prediction

        fold_row = OrderedDict(
            [
                ("fold", fold_id + 1),
                ("train_n", int(train_mask.sum())),
                ("test_n", int(test_mask.sum())),
                ("test_sources", len(test_groups)),
                ("training_fold_interactions", "; ".join(fold_names)),
            ]
        )
        for method in [
            "No explicit interactions",
            "Full-data discovery",
            "Training-fold discovery",
        ]:
            fold_metrics = calculate_metrics(
                target[test_mask], prediction_sets[method][test_mask]
            )
            fold_row["{}_mape_pct".format(method)] = fold_metrics["mape_pct"]
        fold_rows.append(fold_row)

    # Pool the out-of-fold predictions so every original record appears exactly
    # once in the reported evaluation.
    metrics_rows = []
    for method, prediction in prediction_sets.items():
        if np.any(~np.isfinite(prediction)):
            raise RuntimeError("Incomplete out-of-fold predictions for {}".format(method))
        row = OrderedDict([("method", method)])
        row.update(calculate_metrics(target, prediction))
        metrics_rows.append(row)
    metrics_frame = pd.DataFrame(metrics_rows)

    # Pairwise source-cluster bootstrap results quantify whether a workflow's
    # MAPE advantage is larger than the uncertainty associated with new sources.
    comparison_rows = []
    comparisons = [
        ("Full-data discovery", "Training-fold discovery"),
        ("Full-data discovery", "No explicit interactions"),
        ("Training-fold discovery", "No explicit interactions"),
    ]
    for method_a, method_b in comparisons:
        result = cluster_bootstrap_difference(
            target,
            prediction_sets[method_a],
            prediction_sets[method_b],
            data[GROUP].values,
            n_bootstrap=args.bootstrap,
            seed=args.seed,
        )
        result.update({"method_a": method_a, "method_b": method_b})
        comparison_rows.append(result)
    comparison_frame = pd.DataFrame(comparison_rows)

    quality_frame = build_quality_metrics(
        target,
        prediction_sets,
        data["quality"].values,
    )
    frequency = dict(selected_counter.most_common())

    # Row-level predictions are kept locally for audits but must not be
    # redistributed with the restricted source data.
    output_frame = data.copy()
    for method, prediction in prediction_sets.items():
        output_frame[method] = prediction

    metrics_frame.to_csv(
        os.path.join(args.output_dir, "metrics.csv"), index=False, encoding="utf-8-sig"
    )
    comparison_frame.to_csv(
        os.path.join(args.output_dir, "paired_comparisons.csv"),
        index=False,
        encoding="utf-8-sig",
    )
    quality_frame.to_csv(
        os.path.join(args.output_dir, "quality_bin_metrics.csv"),
        index=False,
        encoding="utf-8-sig",
    )
    pd.DataFrame(fold_rows).to_csv(
        os.path.join(args.output_dir, "fold_metrics.csv"),
        index=False,
        encoding="utf-8-sig",
    )
    pd.DataFrame(discovery_rows).to_csv(
        os.path.join(args.output_dir, "interaction_selection.csv"),
        index=False,
        encoding="utf-8-sig",
    )
    output_frame.to_csv(
        os.path.join(args.output_dir, "out_of_fold_predictions.csv"),
        index=False,
        encoding="utf-8-sig",
    )
    draw_figures(
        output_frame,
        metrics_frame,
        quality_frame,
        frequency,
        figure_dir,
    )

    summary = {
        "data_file": os.path.abspath(args.data),
        "n_rows": int(len(data)),
        "n_source_groups": int(data[GROUP].nunique()),
        "n_refrigerants": int(data["refrigerant"].nunique()),
        "folds": args.folds,
        "max_interactions": args.max_interactions,
        "seed": args.seed,
        "full_data_discovery": full_discovered,
        "training_fold_selection_frequency": frequency,
        "metrics": metrics_frame.to_dict(orient="records"),
        "paired_comparisons": comparison_frame.to_dict(orient="records"),
        "runtime_seconds": round(time.time() - started, 2),
        "software": {
            "python": sys.version.split()[0],
            "numpy": np.__version__,
            "pandas": pd.__version__,
            "xgboost": __import__("xgboost").__version__,
            "interpret": __import__("interpret").__version__,
        },
    }
    with open(
        os.path.join(args.output_dir, "summary.json"), "w", encoding="utf-8"
    ) as handle:
        json.dump(summary, handle, indent=2, ensure_ascii=False)

    print("\nOverall metrics")
    print(metrics_frame.to_string(index=False))
    print("\nPaired source-cluster bootstrap comparisons")
    print(comparison_frame.to_string(index=False))
    print("\nCompleted in {:.2f} seconds".format(summary["runtime_seconds"]))


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data",
        default=os.path.join(
            os.path.dirname(__file__),
            "..",
            "data",
            "boiling_data.xlsx",
        ),
    )
    parser.add_argument(
        "--output-dir",
        default=os.path.join(os.path.dirname(__file__), "..", "results"),
    )
    parser.add_argument("--folds", type=int, default=5)
    parser.add_argument("--max-interactions", type=int, default=8)
    parser.add_argument("--bootstrap", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument(
        "--quick",
        action="store_true",
        help="Use the first eight source groups for an execution smoke test.",
    )
    return parser.parse_args()


if __name__ == "__main__":
    run(parse_args())
