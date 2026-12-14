"""Public, read-only CampusIQ ML demonstration."""

from pathlib import Path
import json

import joblib
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
MODEL_PATH = ROOT / "models" / "placement_model.joblib"
METRICS_PATH = ROOT / "models" / "metrics.json"

st.set_page_config(page_title="CampusIQ | Public ML Demo", page_icon="🎓", layout="wide")

st.title("🎓 CampusIQ — AI Placement Analytics")
st.caption("Public ML demonstration · No account required · No student records are collected")

st.write(
    "Explore a machine-learning estimate using academic, skills and preparation "
    "features. This is a standalone demonstration of the trained prediction model; "
    "it is not the full institutional placement-management system."
)

if not MODEL_PATH.exists():
    st.error("The trained model artifact is missing. Please check the repository deployment.")
    st.stop()

@st.cache_resource
def load_model():
    return joblib.load(MODEL_PATH)

@st.cache_data
def load_metrics():
    if METRICS_PATH.exists():
        return json.loads(METRICS_PATH.read_text(encoding="utf-8"))
    return {}

model = load_model()
metrics = load_metrics()
test = metrics.get("test_metrics", {}).get("LogisticRegression", {})

st.subheader("Try a placement prediction")
st.caption("Enter sample values. Fields are processed locally by this demo; do not enter personal identifiers.")

with st.form("prediction_form"):
    c1, c2 = st.columns(2)
    with c1:
        cgpa = st.number_input("CGPA (out of 10)", min_value=0.0, max_value=10.0, value=8.0, step=0.1)
        internships = st.number_input("Number of internships", min_value=0, max_value=20, value=1, step=1)
        projects = st.number_input("Number of projects", min_value=0, max_value=30, value=3, step=1)
        workshops = st.number_input("Workshops / certifications", min_value=0, max_value=30, value=2, step=1)
        aptitude = st.number_input("Aptitude test score (0–100)", min_value=0.0, max_value=100.0, value=75.0, step=1.0)
    with c2:
        soft_skills = st.number_input("Soft skills rating (1–5)", min_value=1.0, max_value=5.0, value=4.0, step=0.5)
        extracurricular = st.selectbox("Extracurricular activities", ["Yes", "No"])
        training = st.selectbox("Placement training", ["Yes", "No"])
        ssc = st.number_input("SSC marks (%)", min_value=0.0, max_value=100.0, value=85.0, step=1.0)
        hsc = st.number_input("HSC marks (%)", min_value=0.0, max_value=100.0, value=80.0, step=1.0)
    submitted = st.form_submit_button("Estimate placement outcome", type="primary", use_container_width=True)

if submitted:
    row = pd.DataFrame([{
        "CGPA": cgpa,
        "Internships": internships,
        "Projects": projects,
        "Workshops/Certifications": workshops,
        "AptitudeTestScore": aptitude,
        "SoftSkillsRating": soft_skills,
        "ExtracurricularActivities": extracurricular,
        "PlacementTraining": training,
        "SSC_Marks": ssc,
        "HSC_Marks": hsc,
    }])
    try:
        prediction = int(model.predict(row)[0])
        probability = float(model.predict_proba(row)[0, 1])
        st.divider()
        st.subheader("Model output")
        left, right = st.columns(2)
        left.metric("Predicted class", "Placed" if prediction == 1 else "Not placed")
        right.metric("Estimated placement probability", f"{probability:.1%}")
        st.progress(max(0.0, min(1.0, probability)))
        st.info(
            "This probability is a model estimate, not a personal forecast or "
            "guarantee. It reflects patterns in the source dataset and may not "
            "generalize to your institution or current recruitment market."
        )
    except Exception as exc:
        st.error(f"Prediction could not be generated: {exc}")

st.divider()
st.subheader("Model evaluation")
st.write(f"Selected model: **{metrics.get('selected_model', 'Logistic Regression')}**")
if test:
    cols = st.columns(5)
    for col, label, key in zip(
        cols,
        ["Accuracy", "Precision", "Recall", "F1 score", "ROC-AUC"],
        ["accuracy", "precision", "recall", "f1_score", "roc_auc"],
    ):
        col.metric(label, f"{float(test.get(key, 0)):.3f}")

st.caption(
    "Evaluation uses the held-out test split of the public "
    "surya5678/Campus_Recruitment_CSV dataset. The model was trained on "
    "historical dataset records, not on live student records."
)

plot_cols = st.columns(2)
for col, filename, title in [
    (plot_cols[0], "roc_curve.png", "ROC curve"),
    (plot_cols[1], "pr_curve.png", "Precision–recall curve"),
]:
    path = ROOT / "models" / filename
    if path.exists():
        col.markdown(f"**{title}**")
        col.image(str(path), use_container_width=True)

st.markdown("---")
st.caption("CampusIQ · Public demo is read-only and does not expose the private API, database, student search, or AI-agent features.")
