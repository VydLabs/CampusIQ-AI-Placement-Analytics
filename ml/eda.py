"""Exploratory data analysis (EDA) plot generation on training split."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns

CAMPUSIQ_ROOT = Path(__file__).resolve().parents[1]
if str(CAMPUSIQ_ROOT) not in sys.path:
    sys.path.insert(0, str(CAMPUSIQ_ROOT))

from ml.ingest import NUMERIC_FEATURES, TARGET_COLUMN, normalize_target_series  # noqa: E402


def generate_eda_plots(
    train_csv: Path | None = None,
    output_dir: Path | None = None,
) -> dict[str, str]:
    """Generate required EDA plots from training data only (avoiding leakage)."""
    src = train_csv or (CAMPUSIQ_ROOT / "data" / "processed" / "train.csv")
    out = output_dir or (CAMPUSIQ_ROOT / "models" / "eda")
    out.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(src)
    df["PlacedBinary"] = normalize_target_series(df[TARGET_COLUMN])
    sns.set_theme(style="whitegrid")

    saved: dict[str, str] = {}

    def _save(fig: plt.Figure, filename: str, key: str) -> None:
        path = out / filename
        fig.tight_layout()
        fig.savefig(path, dpi=150)
        plt.close(fig)
        saved[key] = str(path)

    # 1. Placement class distribution
    fig, ax = plt.subplots(figsize=(6, 4))
    sns.countplot(data=df, x=TARGET_COLUMN, hue=TARGET_COLUMN, palette="Set2", legend=False, ax=ax)
    ax.set_title("Training Split Placement Class Distribution")
    _save(fig, "class_distribution.png", "class_distribution")

    # 2. CGPA vs placement
    fig, ax = plt.subplots(figsize=(7, 4.5))
    sns.boxplot(data=df, x=TARGET_COLUMN, y="CGPA", hue=TARGET_COLUMN, palette="Set2", legend=False, ax=ax)
    ax.set_title("CGPA vs Placement Status")
    _save(fig, "cgpa_vs_placement.png", "cgpa_vs_placement")

    # 3. Internships vs placement
    fig, ax = plt.subplots(figsize=(7, 4.5))
    rate_intern = df.groupby("Internships")["PlacedBinary"].mean().reset_index()
    sns.barplot(data=rate_intern, x="Internships", y="PlacedBinary", color="#2563EB", ax=ax)
    ax.set_ylabel("Placement Rate")
    ax.set_title("Internship Count vs Placement Rate")
    _save(fig, "internships_vs_placement.png", "internships_vs_placement")

    # 4. Projects vs placement
    fig, ax = plt.subplots(figsize=(7, 4.5))
    rate_proj = df.groupby("Projects")["PlacedBinary"].mean().reset_index()
    sns.barplot(data=rate_proj, x="Projects", y="PlacedBinary", color="#0EA5E9", ax=ax)
    ax.set_ylabel("Placement Rate")
    ax.set_title("Project Count vs Placement Rate")
    _save(fig, "projects_vs_placement.png", "projects_vs_placement")

    # 5. Aptitude score vs placement
    fig, ax = plt.subplots(figsize=(7, 4.5))
    sns.kdeplot(data=df, x="AptitudeTestScore", hue=TARGET_COLUMN, fill=True, common_norm=False, ax=ax)
    ax.set_title("Aptitude Test Score vs Placement Status")
    _save(fig, "aptitude_vs_placement.png", "aptitude_vs_placement")

    # 6. Soft-skills rating vs placement
    fig, ax = plt.subplots(figsize=(7, 4.5))
    sns.boxplot(
        data=df,
        x=TARGET_COLUMN,
        y="SoftSkillsRating",
        hue=TARGET_COLUMN,
        palette="Set2",
        legend=False,
        ax=ax,
    )
    ax.set_title("Soft Skills Rating vs Placement Status")
    _save(fig, "soft_skills_vs_placement.png", "soft_skills_vs_placement")

    # 7. Placement training vs placement
    fig, ax = plt.subplots(figsize=(6.5, 4.5))
    rate_train = df.groupby("PlacementTraining")["PlacedBinary"].mean().reset_index()
    sns.barplot(data=rate_train, x="PlacementTraining", y="PlacedBinary", color="#10B981", ax=ax)
    ax.set_ylabel("Placement Rate")
    ax.set_title("Placement Training vs Placement Rate")
    _save(fig, "placement_training_vs_placement.png", "placement_training_vs_placement")

    # 8. Feature distributions grid
    fig, axes = plt.subplots(2, 4, figsize=(15, 7))
    for ax_i, col in zip(axes.flat, NUMERIC_FEATURES):
        sns.histplot(df[col].dropna(), kde=True, ax=ax_i, color="#3B82F6")
        ax_i.set_title(col)
    fig.suptitle("Numeric Feature Distributions (Training Split)")
    _save(fig, "feature_distributions.png", "feature_distributions")

    # 9. Correlation analysis
    fig, ax = plt.subplots(figsize=(9, 7))
    corr = df[NUMERIC_FEATURES + ["PlacedBinary"]].corr()
    sns.heatmap(corr, annot=True, fmt=".2f", cmap="coolwarm", center=0, ax=ax)
    ax.set_title("Feature & Target Correlation Matrix (Training Split)")
    _save(fig, "correlation_matrix.png", "correlation_matrix")

    (out / "eda_manifest.json").write_text(json.dumps(saved, indent=2), encoding="utf-8")
    return saved


if __name__ == "__main__":
    plots = generate_eda_plots()
    print(f"Generated {len(plots)} EDA plots.")
