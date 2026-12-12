"""Pydantic schemas for ML prediction and evaluation metadata."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class PlacementPredictRequest(BaseModel):
    CGPA: float = Field(ge=0.0, le=10.0)
    Internships: int = Field(ge=0, le=20)
    Projects: int = Field(ge=0, le=50)
    Workshops_Certifications: int = Field(alias="Workshops/Certifications", ge=0, le=50)
    AptitudeTestScore: float = Field(ge=0.0, le=100.0)
    SoftSkillsRating: float = Field(ge=0.0, le=5.0)
    ExtracurricularActivities: Literal["Yes", "No"]
    PlacementTraining: Literal["Yes", "No"]
    SSC_Marks: float = Field(ge=0.0, le=100.0)
    HSC_Marks: float = Field(ge=0.0, le=100.0)

    model_config = {"populate_by_name": True}

    def to_feature_dict(self) -> dict[str, Any]:
        return {
            "CGPA": self.CGPA,
            "Internships": self.Internships,
            "Projects": self.Projects,
            "Workshops/Certifications": self.Workshops_Certifications,
            "AptitudeTestScore": self.AptitudeTestScore,
            "SoftSkillsRating": self.SoftSkillsRating,
            "ExtracurricularActivities": self.ExtracurricularActivities,
            "PlacementTraining": self.PlacementTraining,
            "SSC_Marks": self.SSC_Marks,
            "HSC_Marks": self.HSC_Marks,
        }


class FeatureContribution(BaseModel):
    feature: str
    impact: float
    direction: str


class PlacementPredictResponse(BaseModel):
    predicted_class: str
    placement_probability: float | None
    model_used: str
    contributing_features: list[FeatureContribution]
    explanation: str
    disclaimer: str
