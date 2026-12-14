"""Dataset ingestion for CampusIQ ML pipeline.

Loads `surya5678/Campus_Recruitment_CSV` from Hugging Face Datasets while
preserving original train, validation, and test splits without re-splitting.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

CAMPUSIQ_ROOT = Path(__file__).resolve().parents[1]
if str(CAMPUSIQ_ROOT) not in sys.path:
    sys.path.insert(0, str(CAMPUSIQ_ROOT))

from backend.config import settings  # noqa: E402

FEATURE_COLUMNS: list[str] = [
    "CGPA",
    "Internships",
    "Projects",
    "Workshops/Certifications",
    "AptitudeTestScore",
    "SoftSkillsRating",
    "ExtracurricularActivities",
    "PlacementTraining",
    "SSC_Marks",
    "HSC_Marks",
]
TARGET_COLUMN = "PlacementStatus"
NUMERIC_FEATURES: list[str] = [
    "CGPA",
    "Internships",
    "Projects",
    "Workshops/Certifications",
    "AptitudeTestScore",
    "SoftSkillsRating",
    "SSC_Marks",
    "HSC_Marks",
]
CATEGORICAL_FEATURES: list[str] = [
    "ExtracurricularActivities",
    "PlacementTraining",
]
EXPECTED_COLUMNS = FEATURE_COLUMNS + [TARGET_COLUMN]


def normalize_target_series(series: pd.Series) -> pd.Series:
    """Normalize PlacementStatus labels to binary {0, 1}."""
    mapping = {
        "placed": 1,
        "1": 1,
        "yes": 1,
        "notplaced": 0,
        "not placed": 0,
        "0": 0,
        "no": 0,
    }
    normalized = series.astype(str).str.strip().str.lower().map(mapping)
    if normalized.isna().any():
        unknown = series[normalized.isna()].unique().tolist()
        raise ValueError(f"Unrecognized PlacementStatus values: {unknown}")
    return normalized.astype(int)


def clean_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """Validate schema and standardize types without dropping rows or fitting stats."""
    missing_cols = [c for c in EXPECTED_COLUMNS if c not in df.columns]
    if missing_cols:
        raise ValueError(f"Dataset missing required columns: {missing_cols}")

    cleaned = df[EXPECTED_COLUMNS].copy()
    for col in NUMERIC_FEATURES:
        cleaned[col] = pd.to_numeric(cleaned[col], errors="coerce")
    for col in CATEGORICAL_FEATURES + [TARGET_COLUMN]:
        cleaned[col] = cleaned[col].astype(str).str.strip()
    return cleaned

def clean_dataset_splits(
    splits: dict[str, pd.DataFrame],
) -> tuple[dict[str, pd.DataFrame], dict[str, Any]]:
    """Remove conflicting labels and cross-split duplicates without leakage."""
    split_order = ("train", "validation", "test")

    missing_splits = [s for s in split_order if s not in splits]
    if missing_splits:
        raise ValueError(f"Missing required splits: {missing_splits}")

    cleaned = {
        split: clean_dataframe(splits[split]).reset_index(drop=True)
        for split in split_order
    }

    original_rows = {s: len(cleaned[s]) for s in split_order}

    combined_parts = []
    for split in split_order:
        part = cleaned[split].copy()
        part["_source_split"] = split
        combined_parts.append(part)

    combined = pd.concat(combined_parts, ignore_index=True)

    # Remove every feature combination associated with conflicting labels.
    conflicting = (
        combined.groupby(FEATURE_COLUMNS, dropna=False)[TARGET_COLUMN]
        .nunique()
    )
    conflicting_keys = conflicting[conflicting > 1].index

    if len(conflicting_keys):
        key_index = pd.MultiIndex.from_frame(combined[FEATURE_COLUMNS])
        conflict_mask = key_index.isin(conflicting_keys)
        conflicting_rows = combined.loc[conflict_mask].copy()
    else:
        conflict_mask = pd.Series(False, index=combined.index)
        conflicting_rows = combined.iloc[0:0].copy()

    conflicting_rows_removed = (
        conflicting_rows["_source_split"].value_counts().to_dict()
    )

    combined = combined.loc[~conflict_mask].copy()

    # Remove exact duplicates, preserving train > validation > test priority.
    before_dedup = len(combined)
    combined = combined.drop_duplicates(
        subset=FEATURE_COLUMNS + [TARGET_COLUMN],
        keep="first",
    )
    duplicates_removed_total = before_dedup - len(combined)

    duplicates_removed_by_split = {}
    for split in split_order:
        before = original_rows[split] - conflicting_rows_removed.get(split, 0)
        after = int((combined["_source_split"] == split).sum())
        duplicates_removed_by_split[split] = before - after

    result = {
        split: combined.loc[
            combined["_source_split"] == split,
            EXPECTED_COLUMNS,
        ].reset_index(drop=True)
        for split in split_order
    }

    # Verify that no feature combinations overlap between splits.
    overlap_report = {}
    for first, second in (
        ("train", "validation"),
        ("train", "test"),
        ("validation", "test"),
    ):
        first_keys = pd.MultiIndex.from_frame(result[first][FEATURE_COLUMNS])
        second_keys = pd.MultiIndex.from_frame(result[second][FEATURE_COLUMNS])
        overlap_report[f"{first}_{second}"] = int(
            first_keys.isin(second_keys).sum()
        )

    if any(overlap_report.values()):
        raise ValueError(
            f"Cross-split feature overlaps remain: {overlap_report}"
        )

    report = {
        "original_rows": original_rows,
        "conflicting_feature_combinations": int(len(conflicting_keys)),
        "conflicting_rows_removed": {
            s: int(conflicting_rows_removed.get(s, 0))
            for s in split_order
        },
        "exact_duplicate_rows_removed": {
            s: int(duplicates_removed_by_split[s])
            for s in split_order
        },
        "cleaned_rows": {s: len(result[s]) for s in split_order},
        "total_original_rows": int(sum(original_rows.values())),
        "total_cleaned_rows": int(sum(len(result[s]) for s in split_order)),
        "total_rows_removed": int(
            sum(original_rows.values())
            - sum(len(result[s]) for s in split_order)
        ),
        "remaining_cross_split_feature_overlaps": overlap_report,
        "policy": (
            "Remove all conflicting feature combinations; then remove exact "
            "feature-target duplicates using train > validation > test priority."
        ),
    }

    return result, report



def ingest_dataset(
    dataset_id: str | None = None,
    hf_token: str | None = None,
    raw_dir: Path | None = None,
    processed_dir: Path | None = None,
) -> dict[str, Any]:
    """Download, clean, and persist the original dataset splits."""
    from datasets import load_dataset

    ds_id = (dataset_id or settings.HF_DATASET_ID).strip()
    token_value = hf_token if hf_token is not None else settings.HF_TOKEN
    token = (token_value or "").strip() or None

    out_raw = raw_dir or (CAMPUSIQ_ROOT / "data" / "raw")
    out_proc = processed_dir or (CAMPUSIQ_ROOT / "data" / "processed")

    out_raw.mkdir(parents=True, exist_ok=True)
    out_proc.mkdir(parents=True, exist_ok=True)

    dataset = load_dataset(ds_id, token=token)

    required_splits = ("train", "validation", "test")
    available_splits = list(dataset.keys())

    if not all(split in dataset for split in required_splits):
        raise ValueError(
            f"Dataset '{ds_id}' must expose splits "
            f"{required_splits}, found {available_splits}."
        )

    raw_splits: dict[str, pd.DataFrame] = {}

    # Preserve original downloaded splits.
    for split in required_splits:
        raw_df = dataset[split].to_pandas()
        raw_df.to_csv(out_raw / f"huggingface_{split}.csv", index=False)
        raw_splits[split] = raw_df

    # Clean all splits together to prevent cross-split leakage.
    cleaned_splits, cleaning_report = clean_dataset_splits(raw_splits)

    split_stats: dict[str, dict[str, Any]] = {}

    for split in required_splits:
        clean_df = cleaned_splits[split]
        clean_df.to_csv(out_proc / f"{split}.csv", index=False)

        split_stats[split] = {
            "rows": int(len(clean_df)),
            "columns": list(clean_df.columns),
            "target_distribution": {
                str(key): int(value)
                for key, value in clean_df[TARGET_COLUMN]
                .value_counts()
                .items()
            },
        }

    metadata = {
         "dataset_id": ds_id,
    "ingested_at_utc": datetime.now(timezone.utc).isoformat(),
    "splits_preserved": True,
    "splits": split_stats,
    "cleaning": cleaning_report,
    "total_rows": int(sum(s["rows"] for s in split_stats.values())),
    "limitations": [
        "Source dataset contains conflicting placement labels "
        "for identical feature combinations.",
        "All conflicting feature combinations were excluded.",
        "Exact duplicate feature-target records were removed.",
        "Dataset does not contain student identities, company names, "
        "branches, salaries or placement years.",
        "Predictions are experimental estimates, not guarantees "
        "of individual placement outcomes.",
    ],
    "note": (
        "ML dataset kept strictly separate from institutional "
        "student records."
    ),
}
    (out_proc / "data_cleaning_report.json").write_text(
        json.dumps(cleaning_report, indent=2),
        encoding="utf-8",
    )

    (out_proc / "dataset_metadata.json").write_text(
        json.dumps(metadata, indent=2),
        encoding="utf-8",
    )

    return metadata

def main() -> int:
    parser = argparse.ArgumentParser(description="Ingest Campus Recruitment dataset from Hugging Face.")
    parser.add_argument("--dataset-id", default=settings.HF_DATASET_ID)
    args = parser.parse_args()
    try:
        meta = ingest_dataset(dataset_id=args.dataset_id)
        print(json.dumps(meta, indent=2))
        return 0
    except Exception as exc:
        print(f"[ERROR] Dataset ingestion failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
