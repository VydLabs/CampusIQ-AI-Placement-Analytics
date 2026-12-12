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


def ingest_dataset(
    dataset_id: str | None = None,
    hf_token: str | None = None,
    raw_dir: Path | None = None,
    processed_dir: Path | None = None,
) -> dict[str, Any]:
    """Download dataset splits from Hugging Face and persist raw & clean files."""
    from datasets import load_dataset

    ds_id = (dataset_id or settings.HF_DATASET_ID).strip()
    token = (hf_token if hf_token is not None else settings.HF_TOKEN).strip() or None
    out_raw = raw_dir or (CAMPUSIQ_ROOT / "data" / "raw")
    out_proc = processed_dir or (CAMPUSIQ_ROOT / "data" / "processed")
    out_raw.mkdir(parents=True, exist_ok=True)
    out_proc.mkdir(parents=True, exist_ok=True)

    dataset = load_dataset(ds_id, token=token)
    required_splits = ("train", "validation", "test")
    available_splits = list(dataset.keys())
    if not all(split in dataset for split in required_splits):
        raise ValueError(
            f"Dataset '{ds_id}' must expose splits {required_splits}, found {available_splits}."
        )

    split_stats: dict[str, dict[str, Any]] = {}
    for split in required_splits:
        raw_df = dataset[split].to_pandas()
        raw_df.to_csv(out_raw / f"{split}.csv", index=False)

        clean_df = clean_dataframe(raw_df)
        clean_df.to_csv(out_proc / f"{split}.csv", index=False)

        split_stats[split] = {
            "rows": int(len(clean_df)),
            "columns": list(clean_df.columns),
            "target_distribution": clean_df[TARGET_COLUMN].value_counts().to_dict(),
        }

    metadata = {
        "dataset_id": ds_id,
        "ingested_at_utc": datetime.now(timezone.utc).isoformat(),
        "splits_preserved": True,
        "splits": split_stats,
        "total_rows": sum(s["rows"] for s in split_stats.values()),
        "note": "ML dataset kept strictly separate from institutional student records.",
    }
    (out_proc / "dataset_metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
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
