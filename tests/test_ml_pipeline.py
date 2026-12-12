"""Tests for ML preprocessing, quality checks, training, persistence, and prediction."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from fastapi.testclient import TestClient

from ml.eda import generate_eda_plots
from ml.ingest import FEATURE_COLUMNS, TARGET_COLUMN, clean_dataframe
from ml.predict import DISCLAIMER, PlacementPredictor
from ml.quality_check import run_quality_audit
from ml.train import train_and_evaluate


def _make_synthetic_ml_split(n: int, seed: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    cgpa = np.round(rng.uniform(5.5, 9.8, n), 2)
    internships = rng.integers(0, 4, n)
    projects = rng.integers(0, 5, n)
    workshops = rng.integers(0, 5, n)
    aptitude = np.round(rng.uniform(45, 98, n), 1)
    soft = np.round(rng.uniform(2.5, 5.0, n), 1)
    extra = rng.choice(["Yes", "No"], size=n)
    training = rng.choice(["Yes", "No"], size=n)
    ssc = np.round(rng.uniform(55, 96, n), 1)
    hsc = np.round(rng.uniform(55, 96, n), 1)
    score = (
        0.7 * (cgpa - 7.0)
        + 0.4 * internships
        + 0.25 * projects
        + 0.03 * (aptitude - 65)
        + np.where(training == "Yes", 0.35, -0.2)
    )
    status = np.where(score > 0.35, "Placed", "NotPlaced")
    return pd.DataFrame(
        {
            "CGPA": cgpa,
            "Internships": internships,
            "Projects": projects,
            "Workshops/Certifications": workshops,
            "AptitudeTestScore": aptitude,
            "SoftSkillsRating": soft,
            "ExtracurricularActivities": extra,
            "PlacementTraining": training,
            "SSC_Marks": ssc,
            "HSC_Marks": hsc,
            "PlacementStatus": status,
        }
    )


def test_ml_pipeline_training_persistence_and_prediction(tmp_path: Path) -> None:
    proc_dir = tmp_path / "processed"
    model_dir = tmp_path / "models"
    eda_dir = model_dir / "eda"
    proc_dir.mkdir(parents=True)

    for split, rows, seed in [("train", 160, 1), ("validation", 50, 2), ("test", 50, 3)]:
        df = clean_dataframe(_make_synthetic_ml_split(rows, seed))
        df.to_csv(proc_dir / f"{split}.csv", index=False)

    audit = run_quality_audit(processed_dir=proc_dir)
    assert audit["splits"]["train"]["row_count"] == 160
    assert (proc_dir / "data_quality_report.json").exists()

    plots = generate_eda_plots(train_csv=proc_dir / "train.csv", output_dir=eda_dir)
    assert len(plots) == 9

    summary = train_and_evaluate(processed_dir=proc_dir, model_dir=model_dir)
    assert summary["selected_model"] in {"LogisticRegression", "RandomForest", "XGBoost"}
    assert (model_dir / "placement_model.joblib").exists()
    assert (model_dir / "metrics.json").exists()
    assert (model_dir / "feature_schema.json").exists()

    predictor = PlacementPredictor(model_dir=model_dir)
    predictor.load()
    result = predictor.predict(
        {
            "CGPA": 8.9,
            "Internships": 2,
            "Projects": 3,
            "Workshops/Certifications": 2,
            "AptitudeTestScore": 86.0,
            "SoftSkillsRating": 4.5,
            "ExtracurricularActivities": "Yes",
            "PlacementTraining": "Yes",
            "SSC_Marks": 88.0,
            "HSC_Marks": 85.0,
        }
    )
    assert result["predicted_class"] in {"Placed", "NotPlaced"}
    assert 0.0 <= result["placement_probability"] <= 1.0
    assert result["disclaimer"] == DISCLAIMER
    assert len(result["contributing_features"]) > 0


def test_ml_predict_endpoint_handles_missing_model(client: TestClient, role_users: dict, tmp_path: Path) -> None:
    officer_h = role_users["officer"]["headers"]
    from backend.api import ml as ml_router

    client.app.dependency_overrides[ml_router.get_ml_predictor] = lambda: PlacementPredictor(model_dir=tmp_path / "no_models")
    try:
        resp = client.post(
            "/api/v1/ml/predict",
            headers=officer_h,
            json={
                "CGPA": 8.5,
                "Internships": 1,
                "Projects": 2,
                "Workshops/Certifications": 2,
                "AptitudeTestScore": 80.0,
                "SoftSkillsRating": 4.2,
                "ExtracurricularActivities": "Yes",
                "PlacementTraining": "Yes",
                "SSC_Marks": 84.0,
                "HSC_Marks": 82.0,
            },
        )
        assert resp.status_code == 503
    finally:
        client.app.dependency_overrides.pop(ml_router.get_ml_predictor, None)
