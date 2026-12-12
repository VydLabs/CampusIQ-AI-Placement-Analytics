"""Placement prediction and local explanation service."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

CAMPUSIQ_ROOT = Path(__file__).resolve().parents[1]
if str(CAMPUSIQ_ROOT) not in sys.path:
    sys.path.insert(0, str(CAMPUSIQ_ROOT))

from backend.config import settings  # noqa: E402
from ml.ingest import FEATURE_COLUMNS  # noqa: E402

DISCLAIMER = (
    "Disclaimer: This prediction is a statistical estimate derived from historical "
    "recruitment dataset patterns and is not a guaranteed placement outcome."
)


class PlacementPredictor:
    """Loads persisted ML pipeline and computes placement predictions + explanations."""

    def __init__(self, model_dir: Path | None = None) -> None:
        self.model_dir = model_dir or settings.ML_MODEL_DIR
        self._pipeline = None
        self._schema: dict[str, Any] = {}
        self._metrics: dict[str, Any] = {}

    def is_ready(self) -> bool:
        return (self.model_dir / "placement_model.joblib").exists()

    def load(self) -> None:
        model_path = self.model_dir / "placement_model.joblib"
        if not model_path.exists():
            raise FileNotFoundError(
                f"Trained model artifact not found at '{model_path}'. Run ml/train.py first."
            )
        self._pipeline = joblib.load(model_path)
        schema_path = self.model_dir / "feature_schema.json"
        if schema_path.exists():
            self._schema = json.loads(schema_path.read_text(encoding="utf-8"))
        metrics_path = self.model_dir / "metrics.json"
        if metrics_path.exists():
            self._metrics = json.loads(metrics_path.read_text(encoding="utf-8"))

    def _ensure_loaded(self) -> None:
        if self._pipeline is None:
            self.load()

    def get_model_info(self) -> dict[str, Any]:
        if not self.is_ready():
            return {"ready": False, "detail": "Model not trained yet."}
        self._ensure_loaded()
        meta_path = self.model_dir / "training_metadata.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
        return {
            "ready": True,
            "selected_model": self._metrics.get("selected_model"),
            "training_metadata": meta,
            "validation_metrics": self._metrics.get("validation_metrics"),
            "test_metrics": self._metrics.get("test_metrics"),
            "global_importance": self._metrics.get("explainability", {}).get("global_importance", []),
        }

    def predict(self, features: dict[str, Any]) -> dict[str, Any]:
        self._ensure_loaded()
        assert self._pipeline is not None

        feature_order = self._schema.get("feature_order", FEATURE_COLUMNS)
        missing = [f for f in feature_order if f not in features]
        if missing:
            raise ValueError(f"Missing required prediction features: {missing}")

        row = {col: features[col] for col in feature_order}
        df = pd.DataFrame([row], columns=feature_order)

        pred_int = int(self._pipeline.predict(df)[0])
        predicted_class = "Placed" if pred_int == 1 else "NotPlaced"

        probability: float | None = None
        if hasattr(self._pipeline, "predict_proba"):
            probability = round(float(self._pipeline.predict_proba(df)[0, 1]), 4)

        contributions = self._explain_instance(df)
        explanation = self._format_explanation(predicted_class, probability, contributions)

        return {
            "predicted_class": predicted_class,
            "placement_probability": probability,
            "model_used": self._metrics.get("selected_model", type(self._pipeline.named_steps["classifier"]).__name__),
            "contributing_features": contributions,
            "explanation": explanation,
            "disclaimer": DISCLAIMER,
        }

    def _explain_instance(self, df: pd.DataFrame) -> list[dict[str, Any]]:
        assert self._pipeline is not None
        preprocessor = self._pipeline.named_steps["preprocessor"]
        clf = self._pipeline.named_steps["classifier"]
        transformed = preprocessor.transform(df)
        names = [
            n.replace("num__", "").replace("cat__", "")
            for n in preprocessor.get_feature_names_out()
        ]

        # Try local SHAP first
        try:
            import shap

            if hasattr(clf, "estimators_") or "xgboost" in type(clf).__module__:
                explainer = shap.TreeExplainer(clf)
                vals = explainer.shap_values(transformed)
                if isinstance(vals, list):
                    shap_vec = np.asarray(vals[1])[0]
                elif np.asarray(vals).ndim == 3:
                    shap_vec = np.asarray(vals)[0, :, 1]
                else:
                    shap_vec = np.asarray(vals)[0]
                return self._top_items(names, shap_vec)
        except Exception:
            pass

        # Fallback: linear log-odds contributions or global importance
        if hasattr(clf, "coef_"):
            contrib = np.asarray(transformed[0], dtype=float) * np.asarray(clf.coef_[0], dtype=float)
            return self._top_items(names, contrib)

        global_imp = self._metrics.get("explainability", {}).get("global_importance", [])
        return [
            {
                "feature": item["feature"],
                "impact": item["importance"],
                "direction": "global_importance",
            }
            for item in global_imp[:5]
        ]

    @staticmethod
    def _top_items(names: list[str], values: np.ndarray, top_k: int = 5) -> list[dict[str, Any]]:
        pairs = sorted(zip(names, values), key=lambda x: abs(float(x[1])), reverse=True)[:top_k]
        return [
            {
                "feature": fname,
                "impact": round(float(val), 4),
                "direction": "positive" if float(val) >= 0 else "negative",
            }
            for fname, val in pairs
        ]

    @staticmethod
    def _format_explanation(
        predicted_class: str,
        probability: float | None,
        contributions: list[dict[str, Any]],
    ) -> str:
        prob_str = f" (estimated placement probability: {probability * 100:.1f}%)" if probability is not None else ""
        if not contributions:
            return f"Model predicted '{predicted_class}'{prob_str}."
        top_desc = ", ".join(f"{c['feature']} ({c['direction']})" for c in contributions[:3])
        return f"Model predicted '{predicted_class}'{prob_str}. Top contributing factors: {top_desc}."
