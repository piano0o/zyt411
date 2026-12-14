"""Aggregate repeated source-grouped experiments for the report.

Each input directory is one complete run with a different random seed. This
script calculates mean and standard deviation across those runs, checks whether
pairwise MAPE differences change direction, and creates report-ready figures.
"""

from __future__ import division, print_function

import argparse
import json
import os
from collections import Counter

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


METHOD_ORDER = [
    "No explicit interactions",
    "Full-data discovery",
    "Training-fold discovery",
]
COLORS = {
    "No explicit interactions": "#8C8C8C",
    "Full-data discovery": "#C95B45",
    "Training-fold discovery": "#2F6B76",
}


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--run-dir",
        action="append",
        dest="run_dirs",
        help="Completed run directory. Repeat once for every random seed.",
    )
    parser.add_argument(
        "--output-dir",
        default=None,
        help="Directory for the combined summary and figures.",
    )
    return parser.parse_args()


def main():
    """Combine completed run directories and write the final summary tables."""
    args = parse_args()
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    run_dirs = args.run_dirs or [
        os.path.join(base, "results"),
        os.path.join(base, "results_seed2"),
        os.path.join(base, "results_seed3"),
    ]
    output_dir = args.output_dir or os.path.join(base, "results_combined")
    os.makedirs(output_dir, exist_ok=True)
    figure_dir = os.path.join(output_dir, "figures")
    os.makedirs(figure_dir, exist_ok=True)

    # Read each run separately so every metric remains traceable to its seed.
    summaries = []
    metric_frames = []
    comparison_frames = []
    quality_frames = []
    discovery_frames = []
    for run_dir in run_dirs:
        with open(os.path.join(run_dir, "summary.json"), "r", encoding="utf-8") as handle:
            summaries.append(json.load(handle))
        metrics = pd.read_csv(os.path.join(run_dir, "metrics.csv"))
        metrics["seed"] = summaries[-1]["seed"]
        metric_frames.append(metrics)
        comparisons = pd.read_csv(os.path.join(run_dir, "paired_comparisons.csv"))
        comparisons["seed"] = summaries[-1]["seed"]
        comparison_frames.append(comparisons)
        quality = pd.read_csv(os.path.join(run_dir, "quality_bin_metrics.csv"))
        quality["seed"] = summaries[-1]["seed"]
        quality_frames.append(quality)
        discovery_frames.append(pd.read_csv(os.path.join(run_dir, "interaction_selection.csv")))

    metrics_all = pd.concat(metric_frames, ignore_index=True)
    comparisons_all = pd.concat(comparison_frames, ignore_index=True)
    quality_all = pd.concat(quality_frames, ignore_index=True)
    discovery_all = pd.concat(discovery_frames, ignore_index=True)

    # Reports the mean, spread and range over repeated grouped partitions.
    summaries_rows = []
    for method in METHOD_ORDER:
        subset = metrics_all[metrics_all["method"] == method]
        row = {"method": method, "runs": int(len(subset))}
        for column in ["mape_pct", "mae", "rmse", "r2", "within_10_pct", "within_20_pct"]:
            row["{}_mean".format(column)] = float(subset[column].mean())
            row["{}_sd".format(column)] = float(subset[column].std(ddof=1))
            row["{}_min".format(column)] = float(subset[column].min())
            row["{}_max".format(column)] = float(subset[column].max())
        summaries_rows.append(row)
    metric_summary = pd.DataFrame(summaries_rows)

    # A negative estimate means method A produced lower MAPE than method B.
    comparison_summary_rows = []
    for (method_a, method_b), subset in comparisons_all.groupby(
        ["method_a", "method_b"], sort=False
    ):
        comparison_summary_rows.append(
            {
                "method_a": method_a,
                "method_b": method_b,
                "runs": int(len(subset)),
                "estimate_mean": float(subset["estimate_mape_difference"].mean()),
                "estimate_sd": float(subset["estimate_mape_difference"].std(ddof=1)),
                "estimate_min": float(subset["estimate_mape_difference"].min()),
                "estimate_max": float(subset["estimate_mape_difference"].max()),
                "positive_runs": int(np.sum(subset["estimate_mape_difference"] > 0)),
            }
        )
    comparison_summary = pd.DataFrame(comparison_summary_rows)

    quality_summary = (
        quality_all.groupby(["method", "quality_bin"], sort=False)[
            ["mape_pct", "n", "within_20_pct"]
        ]
        .agg(["mean", "std"])
        .reset_index()
    )
    quality_summary.columns = [
        "_".join([str(value) for value in column if value]).strip("_")
        for column in quality_summary.columns
    ]
    # Count how often each pair was selected across all training folds. A
    # stable pair is not necessarily a stable source of predictive gain.
    interaction_frequency = Counter(discovery_all["interaction"].tolist())
    frequency_frame = pd.DataFrame(
        [
            {"interaction": interaction, "fold_count": count}
            for interaction, count in interaction_frequency.most_common()
        ]
    )

    metric_summary.to_csv(
        os.path.join(output_dir, "metric_summary.csv"),
        index=False,
        encoding="utf-8-sig",
    )
    comparison_summary.to_csv(
        os.path.join(output_dir, "comparison_summary.csv"),
        index=False,
        encoding="utf-8-sig",
    )
    quality_summary.to_csv(
        os.path.join(output_dir, "quality_summary.csv"),
        index=False,
        encoding="utf-8-sig",
    )
    frequency_frame.to_csv(
        os.path.join(output_dir, "interaction_frequency.csv"),
        index=False,
        encoding="utf-8-sig",
    )

    # Use one shared plotting style so both report figures remain consistent.
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 9,
            "axes.spines.top": False,
            "axes.spines.right": False,
        }
    )

    fig, ax = plt.subplots(figsize=(7.0, 3.5))
    for method in METHOD_ORDER:
        subset = metrics_all[metrics_all["method"] == method]
        ax.plot(
            np.arange(1, len(subset) + 1),
            subset["mape_pct"].values,
            marker="o",
            linewidth=1.7,
            markersize=5,
            color=COLORS[method],
            label=method,
        )
    ax.set_xlabel("Repeated grouped split")
    ax.set_ylabel("MAPE (%)")
    ax.set_xticks(np.arange(1, len(run_dirs) + 1))
    ax.set_title("Variation across repeated source-held-out splits", loc="left")
    ax.legend(frameon=False, fontsize=8)
    fig.tight_layout()
    fig.savefig(
        os.path.join(figure_dir, "repeated_split_mape.png"),
        dpi=300,
    )
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(7.0, 3.7))
    quality_order = ["0-0.2", "0.2-0.4", "0.4-0.6", "0.6-0.8", "0.8-1.0"]
    for method in METHOD_ORDER:
        subset = quality_summary[quality_summary["method"] == method].set_index(
            "quality_bin"
        ).loc[quality_order]
        ax.errorbar(
            quality_order,
            subset["mape_pct_mean"],
            yerr=subset["mape_pct_std"].fillna(0),
            marker="o",
            linewidth=1.6,
            markersize=5,
            capsize=2.5,
            color=COLORS[method],
            label=method,
        )
    ax.set_xlabel("Vapor-quality interval")
    ax.set_ylabel("MAPE (%)")
    ax.set_title("Quality-dependent error across repeated grouped splits", loc="left")
    ax.legend(frameon=False, fontsize=8)
    fig.tight_layout()
    fig.savefig(
        os.path.join(figure_dir, "quality_error_repeated.png"),
        dpi=300,
    )
    plt.close(fig)

    combined = {
        "runs": [summary["seed"] for summary in summaries],
        "metric_summary": metric_summary.to_dict(orient="records"),
        "comparison_summary": comparison_summary.to_dict(orient="records"),
        "interaction_frequency": frequency_frame.to_dict(orient="records"),
    }
    with open(
        os.path.join(output_dir, "combined_summary.json"),
        "w",
        encoding="utf-8",
    ) as handle:
        json.dump(combined, handle, indent=2, ensure_ascii=False)

    print(metric_summary.to_string(index=False))
    print("\n")
    print(comparison_summary.to_string(index=False))


if __name__ == "__main__":
    main()
