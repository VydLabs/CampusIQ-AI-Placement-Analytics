"""Data-quality audit for CampusIQ placement dataset splits."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

CAMPUSIQ_ROOT = Path(__file__).resolve().parents[1]
if str(CAMPUSIQ_ROOT) not in sys.path:
    sys.path.insert(0, str(CAMPUSIQ_ROOT))

from ml.ingest import (  # noqa: E402
    CATEGORICAL_FEATURES,
    FEATURE_COLUMNS,
    NUMERIC_FEATURES,
    TARGET_COLUMN,
)


def _iqr_outlier_counts(df: pd.DataFrame) -> dict[str, int]:
    outliers: dict[str, int] = {}
    for col in NUMERIC_FEATURES:
        series = df[col].dropna()
        if series.empty:
            outliers[col] = 0
            continue
        q1 = float(series.quantile(0.25))
        q3 = float(series.quantile(0.75))
        iqr = q3 - q1
        lower = q1 - 1.5 * iqr
        upper = q3 + 1.5 * iqr
        outliers[col] = int(((series < lower) | (series > upper)).sum())
    return outliers


def run_quality_audit(processed_dir: Path | None = None) -> dict[str, Any]:
    """Audit train, validation, and test splits without silently removing rows."""
    proc = processed_dir or (CAMPUSIQ_ROOT / "data" / "processed")
    splits: dict[str, pd.DataFrame] = {}
    for split in ("train", "validation", "test"):
        path = proc / f"{split}.csv"
        if not path.exists():
            raise FileNotFoundError(f"Processed split not found: {path}. Run ml/ingest.py first.")
        splits[split] = pd.read_csv(path)

    split_reports: dict[str, Any] = {}
    for name, df in splits.items():
        split_reports[name] = {
            "row_count": int(len(df)),
            "missing_values": {col: int(df[col].isna().sum()) for col in df.columns},
            "duplicate_rows_full": int(df.duplicated().sum()),
            "duplicate_feature_rows": int(df.duplicated(subset=FEATURE_COLUMNS).sum()),
            "dtypes": {col: str(dtype) for col, dtype in df.dtypes.items()},
            "class_distribution": df[TARGET_COLUMN].value_counts(dropna=False).to_dict(),
            "categorical_distributions": {
                col: df[col].value_counts(dropna=False).to_dict()
                for col in CATEGORICAL_FEATURES
            },
            "iqr_outlier_counts": _iqr_outlier_counts(df),
            "numeric_summary": df[NUMERIC_FEATURES].describe().round(4).to_dict(),
        }

    # Cross-split feature overlap & conflicting labels
    def _feature_keys(df: pd.DataFrame) -> pd.Series:
        return df[FEATURE_COLUMNS].astype(str).agg("|".join, axis=1)

    keys = {name: set(_feature_keys(df)) for name, df in splits.items()}
    cross_split_overlap = {
        "train_validation_feature_overlap": len(keys["train"] & keys["validation"]),
        "train_test_feature_overlap": len(keys["train"] & keys["test"]),
        "validation_test_feature_overlap": len(keys["validation"] & keys["test"]),
    }

    combined = pd.concat(
        [df.assign(_split=name) for name, df in splits.items()],
        ignore_index=True,
    )
    combined["_fkey"] = _feature_keys(combined)
    label_nunique = combined.groupby("_fkey")[TARGET_COLUMN].nunique()
    conflicting_keys = int((label_nunique > 1).sum())

    limitations = [
        "Dataset lacks student names, registration numbers, branches, company names, salaries, or graduation years.",
        "Any identical feature rows or conflicting labels are documented rather than silently deleted to preserve original split integrity.",
    ]
    if conflicting_keys > 0:
        limitations.append(
            f"Found {conflicting_keys} feature combinations with conflicting PlacementStatus labels across the dataset."
        )

    report = {
        "splits": split_reports,
        "cross_split_overlap": cross_split_overlap,
        "conflicting_label_feature_groups": conflicting_keys,
        "limitations": limitations,
    }

    (proc / "data_quality_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    md_lines = [
        "# CampusIQ ML Data Quality Report",
        "",
        "## Split Summary",
    ]
    for name, rep in split_reports.items():
        md_lines.append(
            f"- **{name}**: {rep['row_count']} rows | "
            f"Full duplicates: {rep['duplicate_rows_full']} | "
            f"Feature duplicates: {rep['duplicate_feature_rows']} | "
            f"Classes: {rep['class_distribution']}"
        )
    md_lines.extend(
        [
            "",
            "## Cross-Split Overlap & Label Conflicts",
            f"- Train ∩ Validation feature vectors: {cross_split_overlap['train_validation_feature_overlap']}",
            f"- Train ∩ Test feature vectors: {cross_split_overlap['train_test_feature_overlap']}",
            f"- Validation ∩ Test feature vectors: {cross_split_overlap['validation_test_feature_overlap']}",
            f"- Conflicting-label feature groups: {conflicting_keys}",
            "",
            "## Documented Limitations",
            *[f"- {item}" for item in limitations],
        ]
    )
    (proc / "data_quality_report.md").write_text("\n".join(md_lines), encoding="utf-8")
    return report


if __name__ == "__main__":
    result = run_quality_audit()
    print(json.dumps(result["cross_split_overlap"], indent=2))
    print("Conflicting label groups:", result["conflicting_label_feature_groups"])
