"""Create a compact audit of the supplied boiling heat-transfer workbook.

The audit is intentionally read-only. It records scale, missingness, source
coverage, duplicate patterns and high-quality coverage before any modelling
choice is made.
"""

from __future__ import division, print_function

import json
import os

import numpy as np
import pandas as pd


FEATURES = [
    "quality",
    "q_kW_m2",
    "G_kg_m2s",
    "Dh_mm",
    "T_sat_K",
    "P_sat_Pa",
]


def main():
    """Inspect All_Data and write machine-readable audit summaries."""
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    data_path = os.path.join(base, "data", "boiling_data.xlsx")
    output_dir = os.path.join(base, "results_combined")
    os.makedirs(output_dir, exist_ok=True)

    # Row 1 is a short workbook preface; variable names are on row 2.
    frame = pd.read_excel(data_path, sheet_name="All_Data", header=1)
    numeric_columns = FEATURES + ["h_W_m2K"]
    # Summaries expose different units and strong skew instead of forcing all
    # variables onto one scale.
    summary_rows = []
    for column in numeric_columns:
        series = pd.to_numeric(frame[column], errors="coerce")
        summary_rows.append(
            {
                "variable": column,
                "n": int(series.notna().sum()),
                "mean": float(series.mean()),
                "sd": float(series.std(ddof=1)),
                "min": float(series.min()),
                "median": float(series.median()),
                "max": float(series.max()),
                "skewness": float(series.skew()),
            }
        )
    pd.DataFrame(summary_rows).to_csv(
        os.path.join(output_dir, "data_variable_summary.csv"),
        index=False,
        encoding="utf-8-sig",
    )

    quality_bins = pd.cut(
        frame["quality"],
        bins=[0.0, 0.2, 0.4, 0.6, 0.8, 1.000001],
        labels=["0-0.2", "0.2-0.4", "0.4-0.6", "0.6-0.8", "0.8-1.0"],
        right=False,
        include_lowest=True,
    )
    quality_counts = quality_bins.value_counts(sort=False).to_dict()

    # Count exact duplicates and repeated physical-condition vectors separately.
    # Repeated conditions can be genuine experiments with different outcomes.
    feature_key = ["refrigerant"] + FEATURES
    feature_duplicates = frame.duplicated(subset=feature_key, keep=False)
    exact_duplicates = frame.duplicated(keep=False)
    duplicate_occurrences = frame.loc[exact_duplicates]
    duplicate_groups = duplicate_occurrences.groupby(list(frame.columns)).size()

    audit = {
        "rows": int(len(frame)),
        "columns": int(frame.shape[1]),
        "missing_cells_total": int(frame.isna().sum().sum()),
        "source_groups": int(frame["source_sheet"].nunique()),
        "refrigerant_labels": int(frame["refrigerant"].nunique()),
        "refrigerant_counts": {
            key: int(value) for key, value in frame["refrigerant"].value_counts().items()
        },
        "source_size_min": int(frame["source_sheet"].value_counts().min()),
        "source_size_median": float(frame["source_sheet"].value_counts().median()),
        "source_size_max": int(frame["source_sheet"].value_counts().max()),
        "exact_duplicate_extra_rows": int(frame.duplicated(keep="first").sum()),
        "exact_duplicate_occurrences": int(exact_duplicates.sum()),
        "exact_duplicate_unique_records": int(len(duplicate_groups)),
        "feature_duplicate_extra_rows": int(
            frame.duplicated(subset=feature_key, keep="first").sum()
        ),
        "feature_duplicate_occurrences": int(feature_duplicates.sum()),
        "quality_bin_counts": {key: int(value) for key, value in quality_counts.items()},
        "high_quality_rows": int((frame["quality"] >= 0.8).sum()),
        "high_quality_share_pct": float((frame["quality"] >= 0.8).mean() * 100.0),
        "data_sha256": __import__("hashlib").sha256(
            open(data_path, "rb").read()
        ).hexdigest(),
    }
    with open(
        os.path.join(output_dir, "data_audit.json"),
        "w",
        encoding="utf-8",
    ) as handle:
        json.dump(audit, handle, indent=2, ensure_ascii=False)

    print(json.dumps(audit, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
