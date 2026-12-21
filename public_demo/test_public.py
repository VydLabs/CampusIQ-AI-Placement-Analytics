from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from public_demo.service import api
from public_demo import intelligence
from streamlit.testing.v1 import AppTest

client = TestClient(api)


def post(url, **kw):
    res = client.post("/" + url, json=kw)
    assert res.status_code == 200, res.text
    return res.json()


def test_clean_totals_and_scoring():
    stats = post("analytics")
    assert (stats["n"], stats["placed"]) == (9912, 4119)
    assert not any(stats["audit"]["remaining_cross_split_feature_overlaps"].values())
    assert post("analytics", split="test")["n"] == 1483
    assert abs(client.get("/metrics").json()["ROC AUC"] - 0.8658) < 0.001
    assert client.post("/analytics", json={"training": "Maybe"}).status_code == 422
    assert client.post("/analytics", json={"low": 9, "high": 7}).status_code == 422
    assert not post(
        "analytics", low=9.1, high=9.1, internships=2, projects=3, training="No"
    )["n"]


def test_matching_and_notes():
    found = post("search", question="CGPA >= 8 with 2 internships")
    assert found["n"] > 100 and all(
        r["CGPA"] >= 8 and r["Internships"] == 2 for r in found["rows"]
    )
    assert post("search", question="resume")["hits"]
    assert post("search", question="astrobiology", notes="Astrobiology summer course")[
        "hits"
    ][0]["title"].startswith("Your notes")
    assert not post("search", question="astrobiology")["hits"]


def test_workflows(monkeypatch):
    assert (
        "15.59%" in post("ask", question="Compare placement rates by training")["facts"]
    )
    assert (
        "Coverage check" in post("ask", question="What is the highest salary?")["trace"]
    )
    monkeypatch.setattr(
        intelligence, "local_answer", lambda *a: "Practice your interview"
    )
    example = dict(
        cgpa=8,
        internships=1,
        projects=2,
        workshops=1,
        aptitude=78,
        soft=4.1,
        activities="Yes",
        training="No",
        ssc=75,
        hsc=80,
    )
    assert 0 < post("scenario", **example)["score"] < 100
    assert (
        "Scenario coach"
        in post("ask", question="Explain my profile", profile=example)["trace"]
    )
    assert client.post("/scenario", json={**example, "cgpa": 11}).status_code == 422
    assert post("ask", question="Explain a join")["answer"] == "Practice your interview"
    assert client.get("/students").status_code == 404
    assert client.post("/ask", json={"question": "   "}).status_code == 422


def test_public_ui():
    at = AppTest.from_file(
        str(Path(__file__).with_name("app.py")), default_timeout=35
    ).run()
    assert at.metric[0].value == "9,912"
    at.radio[0].set_value("Scenario lab").run()
    next(b for b in at.button if b.label == "Run scenario").click().run()
    assert len(at.metric) == 3
    at.radio[0].set_value("Ask CampusIQ").run()
    next(b for b in at.button if b.label.startswith("Compare")).click().run()
    assert at.info and "15.59%" in at.info[0].value
    assert not at.exception
