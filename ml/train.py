"""Model training, comparison, evaluation, SHAP explainability, and persistence."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

CAMPUSIQ_ROOT = Path(__file__).resolve().parents[1]
if str(CAMPUSIQ_ROOT) not in sys.path:
    sys.path.insert(0, str(CAMPUSIQ_ROOT))

from ml.ingest import (  # noqa: E402
    CATEGORICAL_FEATURES,
    FEATURE_COLUMNS,
    NUMERIC_FEATURES,
    TARGET_COLUMN,
    normalize_target_series,
)


def build_preprocessor() -> ColumnTransformer:
    """Create preprocessing transformer fitted strictly on training data."""
    numeric_pipe = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
        ]
    )
    categorical_pipe = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="most_frequent")),
            ("encoder", OneHotEncoder(handle_unknown="ignore", drop="if_binary", sparse_output=False)),
        ]
    )
    return ColumnTransformer(
        transformers=[
            ("num", numeric_pipe, NUMERIC_FEATURES),
            ("cat", categorical_pipe, CATEGORICAL_FEATURES),
        ],
        remainder="drop",
    )


def evaluate_classifier(pipeline: Pipeline, X: pd.DataFrame, y: pd.Series) -> dict[str, Any]:
    """Compute classification metrics on a given evaluation split."""
    y_pred = pipeline.predict(X)
    if hasattr(pipeline, "predict_proba"):
        y_prob = pipeline.predict_proba(X)[:, 1]
    else:
        y_prob = pipeline.decision_function(X)

    return {
        "accuracy": round(float(accuracy_score(y, y_pred)), 4),
        "precision": round(float(precision_score(y, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y, y_pred, zero_division=0)), 4),
        "f1_score": round(float(f1_score(y, y_pred, zero_division=0)), 4),
        "roc_auc": round(float(roc_auc_score(y, y_prob)), 4),
        "confusion_matrix": confusion_matrix(y, y_pred).tolist(),
        "classification_report": classification_report(y, y_pred, output_dict=True, zero_division=0),
    }


def _plot_curves(
    models: dict[str, Pipeline],
    X_test: pd.DataFrame,
    y_test: pd.Series,
    out_dir: Path,
) -> tuple[str, str]:
    # ROC curve
    fig_roc, ax_roc = plt.subplots(figsize=(7, 5))
    for name, pipe in models.items():
        y_prob = pipe.predict_proba(X_test)[:, 1]
        fpr, tpr, _ = roc_curve(y_test, y_prob)
        auc_val = roc_auc_score(y_test, y_prob)
        ax_roc.plot(fpr, tpr, label=f"{name} (AUC = {auc_val:.3f})")
    ax_roc.plot([0, 1], [0, 1], linestyle="--", color="gray", label="Random")
    ax_roc.set_xlabel("False Positive Rate")
    ax_roc.set_ylabel("True Positive Rate")
    ax_roc.set_title("Test Set ROC Curves")
    ax_roc.legend(loc="lower right")
    roc_path = out_dir / "roc_curve.png"
    fig_roc.tight_layout()
    fig_roc.savefig(roc_path, dpi=150)
    plt.close(fig_roc)

    # Precision-Recall curve
    fig_pr, ax_pr = plt.subplots(figsize=(7, 5))
    for name, pipe in models.items():
        y_prob = pipe.predict_proba(X_test)[:, 1]
        prec, rec, _ = precision_recall_curve(y_test, y_prob)
        ax_pr.plot(rec, prec, label=name)
    ax_pr.set_xlabel("Recall")
    ax_pr.set_ylabel("Precision")
    ax_pr.set_title("Test Set Precision-Recall Curves")
    ax_pr.legend(loc="lower left")
    pr_path = out_dir / "pr_curve.png"
    fig_pr.tight_layout()
    fig_pr.savefig(pr_path, dpi=150)
    plt.close(fig_pr)

    return str(roc_path), str(pr_path)


def _compute_global_explainability(
    best_name: str,
    best_pipeline: Pipeline,
    X_train: pd.DataFrame,
    X_val: pd.DataFrame,
    out_dir: Path,
) -> dict[str, Any]:
    """Compute SHAP global feature importance when compatible, with clean fallback."""
    preprocessor = best_pipeline.named_steps["preprocessor"]
    clf = best_pipeline.named_steps["classifier"]
    feature_names = list(preprocessor.get_feature_names_out())
    X_bg = preprocessor.transform(X_train.iloc[: min(150, len(X_train))])
    X_eval = preprocessor.transform(X_val.iloc[: min(200, len(X_val))])

    shap_method = "unavailable"
    mean_abs_shap: list[float] | None = None

    try:
        import shap

        if hasattr(clf, "estimators_") or "xgboost" in type(clf).__module__:
            explainer = shap.TreeExplainer(clf)
            raw_vals = explainer.shap_values(X_eval)
            if isinstance(raw_vals, list):
                arr = np.asarray(raw_vals[1])
            elif np.asarray(raw_vals).ndim == 3:
                arr = np.asarray(raw_vals)[:, :, 1]
            else:
                arr = np.asarray(raw_vals)
            mean_abs_shap = np.mean(np.abs(arr), axis=0).tolist()
            shap_method = "TreeExplainer"
        else:
            explainer = shap.LinearExplainer(clf, X_bg)
            arr = np.asarray(explainer.shap_values(X_eval))
            mean_abs_shap = np.mean(np.abs(arr), axis=0).tolist()
            shap_method = "LinearExplainer"
    except Exception:
        if hasattr(clf, "feature_importances_"):
            mean_abs_shap = np.asarray(clf.feature_importances_, dtype=float).tolist()
            shap_method = "model_feature_importances"
        elif hasattr(clf, "coef_"):
            mean_abs_shap = np.abs(np.asarray(clf.coef_[0], dtype=float)).tolist()
            shap_method = "linear_coefficients"

    importance_items: list[dict[str, Any]] = []
    if mean_abs_shap is not None and len(mean_abs_shap) == len(feature_names):
        pairs = sorted(zip(feature_names, mean_abs_shap), key=lambda x: x[1], reverse=True)
        importance_items = [
            {"feature": fname.replace("num__", "").replace("cat__", ""), "importance": round(float(val), 5)}
            for fname, val in pairs
        ]

        fig, ax = plt.subplots(figsize=(8, 5))
        names_plot = [p["feature"] for p in importance_items[:12]][::-1]
        vals_plot = [p["importance"] for p in importance_items[:12]][::-1]
        ax.barh(names_plot, vals_plot, color="#2563EB")
        ax.set_xlabel("Mean |Impact|")
        ax.set_title(f"Global Feature Importance ({best_name} via {shap_method})")
        fig.tight_layout()
        fig.savefig(out_dir / "shap_summary.png", dpi=150)
        plt.close(fig)

    return {
        "method": shap_method,
        "global_importance": importance_items,
    }


def train_and_evaluate(
    processed_dir: Path | None = None,
    model_dir: Path | None = None,
) -> dict[str, Any]:
    """Train LR, RF, and XGBoost on train split, select on validation, evaluate on test."""
    proc = processed_dir or (CAMPUSIQ_ROOT / "data" / "processed")
    out = model_dir or (CAMPUSIQ_ROOT / "models")
    out.mkdir(parents=True, exist_ok=True)

    train_df = pd.read_csv(proc / "train.csv")
    val_df = pd.read_csv(proc / "validation.csv")
    test_df = pd.read_csv(proc / "test.csv")

    X_train = train_df[FEATURE_COLUMNS].copy()
    y_train = normalize_target_series(train_df[TARGET_COLUMN])
    X_val = val_df[FEATURE_COLUMNS].copy()
    y_val = normalize_target_series(val_df[TARGET_COLUMN])
    X_test = test_df[FEATURE_COLUMNS].copy()
    y_test = normalize_target_series(test_df[TARGET_COLUMN])

    pos_count = int((y_train == 1).sum())
    neg_count = int((y_train == 0).sum())
    scale_pos_weight = float(neg_count / pos_count) if pos_count > 0 else 1.0

    candidates: dict[str, Any] = {
        "LogisticRegression": LogisticRegression(
            class_weight="balanced",
            max_iter=1000,
            random_state=42,
        ),
        "RandomForest": RandomForestClassifier(
            n_estimators=200,
            max_depth=12,
            min_samples_leaf=2,
            class_weight="balanced",
            random_state=42,
            n_jobs=-1,
        ),
    }

    try:
        from xgboost import XGBClassifier

        candidates["XGBoost"] = XGBClassifier(
            n_estimators=250,
            max_depth=5,
            learning_rate=0.06,
            subsample=0.85,
            colsample_bytree=0.85,
            scale_pos_weight=scale_pos_weight,
            eval_metric="logloss",
            random_state=42,
            n_jobs=-1,
        )
    except Exception:
        pass

    trained_pipelines: dict[str, Pipeline] = {}
    val_metrics: dict[str, dict[str, Any]] = {}
    test_metrics: dict[str, dict[str, Any]] = {}

    for model_name, estimator in candidates.items():
        pipe = Pipeline(
            steps=[
                ("preprocessor", build_preprocessor()),
                ("classifier", estimator),
            ]
        )
        pipe.fit(X_train, y_train)
        trained_pipelines[model_name] = pipe
        val_metrics[model_name] = evaluate_classifier(pipe, X_val, y_val)
    # Select best model using validation ROC-AUC & F1-score (not accuracy alone)
    def _selection_score(metrics: dict[str, Any]) -> float:
        return 0.6 * float(metrics["roc_auc"]) + 0.4 * float(metrics["f1_score"])

    best_name = max(
        val_metrics.keys(),
        key=lambda m: _selection_score(val_metrics[m]),
    )
    best_pipeline = trained_pipelines[best_name]

    # Evaluate only the selected model on the untouched test set.
    test_metrics = {
        best_name: evaluate_classifier(best_pipeline, X_test, y_test)
    }

    # Plot the ROC and PR curves for the best model on the test set.
    roc_path, pr_path = _plot_curves(
        {best_name: best_pipeline},
        X_test,
        y_test,
        out,
    )
    explainability = _compute_global_explainability(best_name, best_pipeline, X_train, X_val, out)

    # Persist artifacts
    joblib.dump(best_pipeline, out / "placement_model.joblib")
    joblib.dump(best_pipeline.named_steps["preprocessor"], out / "preprocessor.joblib")

    feature_schema = {
        "feature_order": FEATURE_COLUMNS,
        "numeric_features": NUMERIC_FEATURES,
        "categorical_features": CATEGORICAL_FEATURES,
        "categorical_values": {
            col: sorted(X_train[col].dropna().astype(str).unique().tolist())
            for col in CATEGORICAL_FEATURES
        },
        "target_mapping": {"NotPlaced": 0, "Placed": 1},
    }
    (out / "feature_schema.json").write_text(json.dumps(feature_schema, indent=2), encoding="utf-8")

    metrics_payload = {
        "selected_model": best_name,
        "selection_criterion": "0.6 * validation_roc_auc + 0.4 * validation_f1",
        "validation_metrics": val_metrics,
        "test_metrics": test_metrics,
        "explainability": explainability,
        "plots": {"roc_curve": roc_path, "pr_curve": pr_path},
    }
    (out / "metrics.json").write_text(json.dumps(metrics_payload, indent=2), encoding="utf-8")

    ds_meta_path = proc / "dataset_metadata.json"
    ds_meta = json.loads(ds_meta_path.read_text(encoding="utf-8")) if ds_meta_path.exists() else {}

    training_meta = {
        "trained_at_utc": datetime.now(timezone.utc).isoformat(),
        "selected_model": best_name,
        "dataset_id": ds_meta.get("dataset_id", "unknown"),
        "split_sizes": {
            "train": int(len(train_df)),
            "validation": int(len(val_df)),
            "test": int(len(test_df)),
        },
        "training_class_balance": {"not_placed": neg_count, "placed": pos_count},
        "imbalance_handling": "Training-only balanced class weights / scale_pos_weight",
        "model_version": "1.0.0",
    }
    (out / "training_metadata.json").write_text(json.dumps(training_meta, indent=2), encoding="utf-8")

    return {
        "selected_model": best_name,
        "validation_metrics": val_metrics,
        "test_metrics": test_metrics,
        "training_metadata": training_meta,
    }


if __name__ == "__main__":
    summary = train_and_evaluate()
    print(f"Selected model: {summary['selected_model']}")
    print("Validation:", json.dumps(summary["validation_metrics"], indent=2))
    print("Test:", json.dumps(summary["test_metrics"], indent=2))
