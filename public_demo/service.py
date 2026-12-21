"""Read-only public FastAPI application, isolated from the institutional routes."""

import hashlib, re
from pathlib import Path
from functools import lru_cache
from typing import Literal
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field, ConfigDict
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import (
    accuracy_score,
    roc_auc_score,
    precision_score,
    recall_score,
    f1_score,
)
import pandas as pd
import numpy as np
from ml.ingest import (
    clean_dataset_splits,
    NUMERIC_FEATURES,
    CATEGORICAL_FEATURES,
    FEATURE_COLUMNS,
)
from public_demo.intelligence import graph, retrieve

api = FastAPI(title="CampusIQ public data", docs_url=None, redoc_url=None)
DIR = Path(__file__).parent
HASHES = {
    "train": "c9ee94194761275e2c4f5c6296b51490d32a5a4084a857036d2a2bf22b38fbad",
    "validation": "6c3fd9fa80066a9de3d69215000dce87a9fb2ca3d3452d1a875a613fd2cec62f",
    "test": "8b9dc66f45bcedb6a48a64bec8fbb04664f2bea8d2e678a8f47cae80e8c59484",
}
NAMES = [
    "CGPA",
    "Internships",
    "Projects",
    "Workshops",
    "Aptitude",
    "Soft skills",
    "Activities",
    "Training",
    "SSC",
    "HSC",
]
FIELDS = dict(zip(FEATURE_COLUMNS, NAMES))


@lru_cache(maxsize=1)
def dataset():
    raw = {}
    for key, sha in HASHES.items():
        path = DIR / "snapshot" / (key + ".csv")
        if hashlib.sha256(path.read_bytes()).hexdigest() != sha:
            raise RuntimeError("Snapshot mismatch")
        raw[key] = pd.read_csv(path)
    clean, audit = clean_dataset_splits(raw)
    data = pd.concat(
        [frame.assign(Split=k) for k, frame in clean.items()], ignore_index=True
    )
    data["Placed"] = data.PlacementStatus.eq("Placed").astype(int)
    return data, audit


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Filters(Input):
    low: float = Field(6.5, ge=6.5, le=9.1)
    high: float = Field(9.1, ge=6.5, le=9.1)
    internships: int = Field(0, ge=0, le=2)
    projects: int = Field(0, ge=0, le=3)
    training: Literal["All", "Yes", "No"] = "All"
    split: Literal["All", "train", "validation", "test"] = "All"


class Profile(Input):
    cgpa: float = Field(ge=0, le=10)
    internships: int = Field(ge=0, le=2)
    projects: int = Field(ge=0, le=3)
    workshops: int = Field(ge=0, le=3)
    aptitude: int = Field(ge=0, le=100)
    soft: float = Field(ge=1, le=5)
    activities: Literal["Yes", "No"]
    training: Literal["Yes", "No"]
    ssc: int = Field(ge=0, le=100)
    hsc: int = Field(ge=0, le=100)


class Question(Input):
    question: str = Field(min_length=1, max_length=550, pattern=r"\S")
    notes: str = Field("", max_length=12000)
    prior: str = Field("", max_length=750)
    filters: Filters = Filters()
    profile: Profile | None = None


def subset(f):
    d = dataset()[0]
    if f.low > f.high:
        raise HTTPException(422, "Check CGPA limits")
    mask = (
        d.CGPA.between(f.low, f.high)
        & (d.Internships >= f.internships)
        & (d.Projects >= f.projects)
    )
    if f.training != "All":
        mask &= d.PlacementTraining.eq(f.training)
    if f.split != "All":
        mask &= d.Split.eq(f.split)
    return d[mask]


def breakdown(d, col):
    g = d.groupby(col).Placed.agg(["size", "sum", "mean"])
    return [
        {
            "Group": str(v),
            "Records": int(r["size"]),
            "Placed": int(r["sum"]),
            "Rate (%)": round(100 * r["mean"], 2),
        }
        for v, r in g.iterrows()
    ]


@api.post("/analytics")
def analytics(f: Filters):
    d = subset(f)
    return dict(
        n=len(d),
        placed=int(d.Placed.sum()),
        cgpa=round(float(d.CGPA.mean()), 2) if len(d) else None,
        audit=dataset()[1],
        groups={label: breakdown(d, col) for col, label in FIELDS.items()},
        overall=round(dataset()[0].Placed.mean() * 100, 2),
    )


@api.post("/records")
def records(f: Filters):
    return subset(f).drop(columns="Placed").rename(columns=FIELDS).to_dict("records")


def encode(d, scaler):
    return np.column_stack(
        [
            scaler.transform(d[NUMERIC_FEATURES]),
            d[CATEGORICAL_FEATURES].eq("Yes").astype(int).values,
        ]
    )


@lru_cache(maxsize=1)
def fitted():
    d = dataset()[0]
    train = d[d.Split == "train"]
    scaler = StandardScaler().fit(train[NUMERIC_FEATURES])
    m = LogisticRegression(class_weight="balanced", max_iter=1000, random_state=42).fit(
        encode(train, scaler), train.Placed
    )
    return m, scaler


@api.get("/metrics")
def evaluate():
    d = dataset()[0]
    model, scaler = fitted()
    test = d[d.Split == "test"]
    p = model.predict_proba(encode(test, scaler))[:, 1]
    metrics = {
        k: round(float(fn(test.Placed, p >= 0.5)), 4)
        for k, fn in [
            ("Accuracy", accuracy_score),
            ("Precision", precision_score),
            ("Recall", recall_score),
            ("F1", f1_score),
        ]
    }
    metrics["ROC AUC"] = round(float(roc_auc_score(test.Placed, p)), 4)
    return metrics


@api.post("/scenario")
def predict(profile: Profile):
    m, s = fitted()
    x = pd.DataFrame([list(profile.model_dump().values())], columns=FEATURE_COLUMNS)
    d = dataset()[0]
    outside = [
        FIELDS[k]
        for k in NUMERIC_FEATURES
        if not d[k].min() <= x[k].iloc[0] <= d[k].max()
    ]
    base = float(m.predict_proba(encode(x, s))[0, 1])
    variants = []
    for k, step in [
        ("CGPA", 0.3),
        ("Internships", 1),
        ("Projects", 1),
        ("AptitudeTestScore", 5),
        ("SoftSkillsRating", 0.3),
        ("Workshops/Certifications", 1),
    ]:
        new = min(x[k].iloc[0] + step, d[k].max())
        if new <= x[k].iloc[0]:
            continue
        score = float(m.predict_proba(encode(x.assign(**{k: new}), s))[0, 1])
        variants.append(
            {
                "Change": f"{FIELDS[k]} to {new:g}",
                "Score (%)": round(score * 100, 2),
                "Difference (pp)": round((score - base) * 100, 2),
            }
        )
    near = d[np.abs(d.CGPA - profile.cgpa) <= 0.201]
    near = near[
        (near.Internships == profile.internships) & (near.Projects == profile.projects)
    ]
    return dict(
        score=round(base * 100, 2),
        outside=outside,
        variants=variants,
        similar=len(near),
        similar_rate=round(near.Placed.mean() * 100, 2) if len(near) else None,
    )


def scope(req):
    d = subset(req.filters)
    q = req.question.lower()
    applied = []
    for name, col in [
        ("cgpa", "CGPA"),
        ("aptitude", "AptitudeTestScore"),
        ("internships?", "Internships"),
        ("projects?", "Projects"),
        ("workshops?", "Workshops/Certifications"),
        ("ssc", "SSC_Marks"),
        ("hsc", "HSC_Marks"),
    ]:
        match = re.search(
            r"\b(?:"
            + name
            + r")\s*(?:score\s*)?(>=|<=|>|<|=|above|over|below|under|at least|of|is)?\s*(\d+(?:\.\d+)?)(\+)?",
            q,
        )
        rev = re.search(
            r"(at least|above|below|over|under)?\s*(\d+(?:\.\d+)?)(\+)?\s+"
            + name
            + r"\b",
            q,
        )
        found = match or rev
        if found:
            op, num, plus = found.groups()
            op = ">=" if plus else op or "="
            fn = {
                ">=": "ge",
                "at least": "ge",
                "<=": "le",
                "<": "lt",
                "below": "lt",
                "under": "lt",
                ">": "gt",
                "above": "gt",
                "over": "gt",
            }.get(op, "eq")
            d = d[getattr(d[col], fn)(float(num))]
            applied.append(f"{FIELDS[col]} {op} {num}")
    if re.search(r"without (placement )?training|no (placement )?training", q):
        d = d[d.PlacementTraining == "No"]
        applied.append("Training No")
    elif re.search(r"with (placement )?training", q):
        d = d[d.PlacementTraining == "Yes"]
        applied.append("Training Yes")
    if re.search(r"no internships?|without (an )?internship", q):
        d = d[d.Internships == 0]
        applied.append("Internships = 0")
    return d, applied


@api.post("/search")
def search(req: Question):
    d, applied = scope(req)
    return {
        "hits": retrieve(req.question, req.notes, 6),
        "filters": applied,
        "n": len(d),
        "rows": (
            d.head(100).rename(columns=FIELDS).drop(columns="Placed").to_dict("records")
            if applied
            else []
        ),
    }


@api.post("/ask")
def ask(req: Question):
    d, applied = scope(req)
    summary = (
        "Active filters"
        + (" + " + ", ".join(applied) if applied else "")
        + f" · {len(d):,} records"
    )
    tables = {}
    if len(d):
        summary += f" · {d.Placed.sum():,} placed ({d.Placed.mean():.2%}) · {len(d)-d.Placed.sum():,} unplaced · mean CGPA {d.CGPA.mean():.2f}"
        for k, v in FIELDS.items():
            if d[k].nunique() <= 5:
                tables[v] = (
                    v
                    + " — "
                    + "; ".join(
                        f"{r['Group']}: {r['Rate (%)']}% placed (n={r['Records']})"
                        for r in breakdown(d, k)
                    )
                )
            else:
                tables[v] = f"Mean {v}: {d[k].mean():.2f}"
    else:
        summary += " · No rate available. Broaden the filters."
    scenario = ""
    if req.profile:
        p = predict(req.profile)
        scenario = (
            f"Scenario score {p['score']}%, hypothetical only. Single changes: "
            + str(p["variants"][:3])
        )
    out = graph.invoke(
        dict(
            question=req.question,
            prior=req.prior,
            notes=req.notes,
            cohort=dict(summary=summary, tables=tables),
            scenario=scenario,
        )
    )
    return {k: out.get(k, "") for k in ["answer", "trace", "facts", "docs"]}
