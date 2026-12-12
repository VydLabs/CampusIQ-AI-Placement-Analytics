"""FastAPI endpoints for ML placement prediction and model metadata."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status

from backend.auth.dependencies import get_current_user
from backend.schemas.ml import PlacementPredictRequest, PlacementPredictResponse
from database.models import User
from ml.predict import PlacementPredictor

router = APIRouter(prefix="/api/v1/ml", tags=["ML Prediction"])
_predictor = PlacementPredictor()


def get_ml_predictor() -> PlacementPredictor:
    return _predictor


@router.get("/info")
def get_ml_info(
    _current_user: User = Depends(get_current_user),
    predictor: PlacementPredictor = Depends(get_ml_predictor),
) -> dict[str, Any]:
    return predictor.get_model_info()


@router.post("/predict", response_model=PlacementPredictResponse)
def predict_placement(
    payload: PlacementPredictRequest,
    _current_user: User = Depends(get_current_user),
    predictor: PlacementPredictor = Depends(get_ml_predictor),
) -> PlacementPredictResponse:
    if not predictor.is_ready():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Placement ML model is not trained yet. Run ml/train.py first.",
        )
    result = predictor.predict(payload.to_feature_dict())
    return PlacementPredictResponse(**result)
