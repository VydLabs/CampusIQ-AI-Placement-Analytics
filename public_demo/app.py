"""CampusIQ public interface. Only the anonymous FastAPI surface is mounted here."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import asyncio
import httpx
import streamlit as st
import pandas as pd
from public_demo.service import api
from public_demo.intelligence import SOURCE

st.set_page_config(
    page_title="CampusIQ · Placement studio", page_icon="🎓", layout="wide"
)


async def request(route, payload):
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=api), base_url="http://campusiq"
    ) as client:
        result = (
            await client.post(route, json=payload)
            if payload is not None
            else await client.get(route)
        )
        result.raise_for_status()
        return result.json()


def call(route, payload=None):
    return asyncio.run(request(route, payload))


st.markdown(
    """<style>
[data-testid="stMainBlockContainer"]{max-width:1280px;padding-top:2.2rem;padding-bottom:4rem}
[data-testid="stMetric"]{padding:16px;border:1px solid #8e9dba44;border-radius:16px;background:#6285ab0a}
[data-testid="stMetricValue"]{font-weight:650;letter-spacing:-1px}
.iq{font-family:system-ui;font-size:26px;letter-spacing:-1px;font-weight:800}.iq span{color:#139c88}
.hero{border-radius:18px;background:linear-gradient(110deg,#102a44,#174565 65%,#066b68);padding:26px 30px;color:white;margin-bottom:5px}
.hero small{color:#9be8d4;font-weight:700;letter-spacing:2px}.hero h1{color:white;font-size:clamp(1.7rem,3vw,2.45rem);padding:9px 0;letter-spacing:-1px}.hero p{margin:0;color:#e0eef4}
[data-testid="stSidebar"] [data-testid="stSidebarUserContent"]{padding-top:1.6rem}
</style>""",
    unsafe_allow_html=True,
)


def open_assistant(prompt):
    st.session_state.workspace = "Ask CampusIQ"
    st.session_state.queued = prompt


with st.sidebar:
    st.markdown('<div class="iq">Campus<span>IQ</span></div>', unsafe_allow_html=True)
    page = st.radio(
        "Workspace",
        ["Overview", "Search", "Scenario lab", "Ask CampusIQ", "Methods"],
        label_visibility="collapsed",
        key="workspace",
    )
    st.divider()
    st.subheader("Cohort filters")
    st.caption("Applies to overview, search and data questions.")
    if st.button("Reset filters", width="stretch"):
        for key in ["cg", "intern", "proj", "training", "split"]:
            st.session_state.pop(key, None)
    low, high = st.slider("CGPA range", 6.5, 9.1, (6.5, 9.1), 0.1, key="cg")
    filters = dict(
        low=low,
        high=high,
        internships=st.slider("Minimum internships", 0, 2, 0, key="intern"),
        projects=st.slider("Minimum projects", 0, 3, 0, key="proj"),
        training=st.selectbox(
            "Placement training", ["All", "Yes", "No"], key="training"
        ),
        split=st.selectbox(
            "Dataset split", ["All", "train", "validation", "test"], key="split"
        ),
    )
    st.caption("Public research data · No student identifiers")
    st.link_button("View original dataset ↗", SOURCE)


def hero(tag, title, copy):
    st.markdown(
        f'<div class="hero"><small>{tag}</small><h1>{title}</h1><p>{copy}</p></div>',
        unsafe_allow_html=True,
    )


def documents(hits):
    for hit in hits:
        with st.expander(hit["title"]):
            st.text(hit["text"])
            st.caption(
                "Source · "
                + (
                    "Session notes"
                    if hit["title"].startswith("Your notes")
                    else "CampusIQ preparation guide"
                )
            )


def notes():
    with st.expander("Add context from your own notes"):
        st.caption(
            "Paste public material only. Up to 12,000 characters. Your notes stay in this session and can be searched or used for answers."
        )
        with st.form("context"):
            value = st.text_area(
                "Notes or placement policy",
                value=st.session_state.get("notes", ""),
                max_chars=12000,
                height=150,
            )
            if st.form_submit_button("Save notes for this session"):
                st.session_state.notes = value
                st.success("Updated. Save an empty box to remove notes.")
    return st.session_state.get("notes", "")


def output(item):
    st.caption(" → ".join(item["trace"]))
    if item["facts"]:
        st.info(item["facts"].replace("\n", "  \n"))
    st.text(item["answer"].replace("**", "").replace("`", ""))
    if item["docs"]:
        st.caption("Retrieved passages")
        documents(item["docs"])


if page == "Overview":
    hero(
        "PLACEMENT ANALYTICS",
        "Explore placement outcomes",
        "Compare academic profiles, training and project experience across the recruitment dataset.",
    )
    data = call("/analytics", filters)
    n = data["n"]
    if not n:
        st.warning("No records match. Widen the CGPA range or reset the filters.")
        st.stop()
    k = data["placed"]
    pct = 100 * k / n
    for col, label, v in zip(
        st.columns(4),
        ["Records", "Placed", "Placement rate", "Mean CGPA"],
        [f"{n:,}", f"{k:,}", f"{pct:.2f}%", f"{data['cgpa']:.2f}"],
    ):
        col.metric(label, v)
    gap = round(pct, 2) - data["overall"]
    st.caption(
        "Showing all cleaned profiles"
        if n == 9912
        else f"All profiles · {data['overall']:.2f}% placed   |   Selection {gap:+.2f} percentage points vs overall"
    )
    st.button(
        "Ask about this group",
        on_click=open_assistant,
        args=("Compare placement rates by training",),
    )
    with st.container(border=True):
        a, b = st.columns([2, 1])
        a.subheader("Placement rate by group")
        by = b.selectbox(
            "Group by",
            [
                "Training",
                "Internships",
                "Projects",
                "CGPA",
                "Aptitude",
                "Soft skills",
                "Workshops",
                "Activities",
                "SSC",
                "HSC",
            ],
            label_visibility="collapsed",
        )
        frame = pd.DataFrame(data["groups"][by])
        left, right = st.columns([1.15, 1])
        with left:
            st.bar_chart(
                frame,
                x="Group",
                y="Rate (%)",
                color="#118875",
                height=270,
                x_label=by,
                y_label="Placed (%)",
            )
        with right:
            st.dataframe(
                frame,
                hide_index=True,
                height=min(280, len(frame) * 36 + 40),
                width="stretch",
            )
            st.download_button(
                "Download group totals",
                frame.to_csv(index=False),
                file_name="campusiq_groups.csv",
                mime="text/csv",
            )
        st.caption(
            "Compare group sizes before drawing conclusions. Associations can reflect selection effects."
        )
    with st.expander("How the 10,000 records were cleaned"):
        st.write(
            "16 rows had conflicting placement labels for identical profiles. Removing those and 72 duplicate rows left 9,912 distinct profiles."
        )
        st.json(data["audit"])
elif page == "Search":
    hero(
        "SEARCH",
        "Find profiles and preparation guides",
        "Search the public data with conditions or look up interview topics and saved notes.",
    )
    extra = notes()
    query = st.text_input(
        "Search",
        placeholder="Try CGPA >= 8 with 2 internships, SQL joins, or resume",
        max_chars=300,
    )
    if query.strip():
        found = call("/search", dict(question=query, filters=filters, notes=extra))
        st.button(
            "Ask CampusIQ about this search",
            on_click=open_assistant,
            args=(
                ("What is the placement rate for " if found["filters"] else "Explain ")
                + query,
            ),
        )
        if found["filters"]:
            st.write("Recognised filters · " + ", ".join(found["filters"]))
            st.caption(f"{found['n']:,} matches in your cohort · showing up to 100")
            if found["rows"]:
                st.dataframe(pd.DataFrame(found["rows"]), hide_index=True)
        if found["hits"]:
            st.subheader("Relevant passages")
            documents(found["hits"])
        if not found["hits"] and not found["filters"]:
            st.info(
                "No matches. Try “aptitude”, “project portfolio” or “CGPA above 8”."
            )
    st.subheader("Browse anonymous profiles")
    st.caption(
        "This table follows the sidebar filters. Use the table toolbar to find a value or export the rows."
    )
    rows = call("/records", filters)
    if rows:
        st.dataframe(pd.DataFrame(rows), hide_index=True, height=360)
    else:
        st.info("No matching records.")
elif page == "Scenario lab":
    hero(
        "MODEL EXPLORER",
        "Try a hypothetical profile",
        "Change one input at a time to see how the model responds. The sidebar does not change the fitted model.",
    )
    st.caption(
        "Use fictional values. Scores are for learning only and should never determine hiring or eligibility."
    )
    with st.form("scenario"):
        a, b = st.columns(2)
        with a:
            cg = st.number_input("CGPA", 0.0, 10.0, 8.0, 0.1)
            internships = st.slider("Internships", 0, 2, 1)
            projects = st.slider("Projects", 0, 3, 2)
            workshops = st.slider("Workshops and certifications", 0, 3, 1)
            aptitude = st.slider("Aptitude score", 0, 100, 78)
        with b:
            soft = st.slider("Soft skills", 1.0, 5.0, 4.1, 0.1)
            activities = st.selectbox("Extracurricular activities", ["Yes", "No"])
            training = st.selectbox("Placement training", ["Yes", "No"])
            ssc = st.slider("SSC marks (%)", 0, 100, 75)
            hsc = st.slider("HSC marks (%)", 0, 100, 80)
        run = st.form_submit_button("Run scenario", type="primary")
    if run:
        st.session_state.profile = dict(
            cgpa=cg,
            internships=internships,
            projects=projects,
            workshops=workshops,
            aptitude=aptitude,
            soft=soft,
            activities=activities,
            training=training,
            ssc=ssc,
            hsc=hsc,
        )
    if "profile" in st.session_state:
        p = call("/scenario", st.session_state.profile)
        st.subheader("Last submitted profile")
        st.button(
            "Discuss this scenario",
            on_click=open_assistant,
            args=(
                "Explain my scenario and suggest a skill to practice without making promises.",
            ),
        )
        a, b, c = st.columns(3)
        a.metric("Model score", str(p["score"]) + "%")
        b.metric("Similar records", p["similar"])
        c.metric(
            "Observed placement rate",
            str(p["similar_rate"]) + "%" if p["similar"] else "—",
        )
        st.caption(
            "Similar profiles have the same project and internship counts and CGPA within 0.2 across the full cleaned sample."
        )
        if p["outside"]:
            st.warning(
                "Outside the observed range: "
                + ", ".join(p["outside"])
                + ". Treat the score with extra caution."
            )
        if p["variants"]:
            st.write("**What changes if one input increases?**")
            st.dataframe(pd.DataFrame(p["variants"]), hide_index=True)
            st.download_button(
                "Download scenario comparison",
                pd.DataFrame(p["variants"]).to_csv(index=False),
                "scenario.csv",
            )
        st.caption(
            "The score comes from class-weighted logistic regression. It is not a calibrated personal probability. Differences are in percentage points and do not show causal effects."
        )
elif page == "Ask CampusIQ":
    hero(
        "AI WORKSPACE",
        "Ask CampusIQ",
        "Explore the data, practise interviews, or ask a general question. The assistant can use your last submitted scenario.",
    )
    st.caption(
        "Qwen 2.5 · 0.5B runs on this app’s server. The first open-ended question downloads the model and may take a minute. Calculations run directly on the dataset. Check generated advice. Do not enter confidential information."
    )
    extra = notes()
    chat = st.session_state.setdefault("messages", [])
    if st.button("Clear conversation"):
        chat.clear()
    for m in chat:
        with st.chat_message("user"):
            st.text(m["q"])
        with st.chat_message("assistant"):
            output(m["result"])
    question = st.session_state.pop("queued", None)
    for col, prompt in zip(
        st.columns(3),
        [
            "Compare placement rates by training",
            "How do I prepare for a SQL interview?",
            "What is the placement rate for CGPA >= 8?",
        ],
    ):
        if col.button(prompt, width="stretch"):
            question = prompt
    question = st.chat_input("Ask a question…", max_chars=550) or question
    if question and question.strip():
        prior = (
            (chat[-1]["q"] + " " + chat[-1]["result"]["answer"])[:700] if chat else ""
        )
        with st.chat_message("user"):
            st.text(question)
        with st.chat_message("assistant"):
            with st.spinner("Checking sources and preparing an answer…"):
                reply = call(
                    "/ask",
                    dict(
                        question=question,
                        prior=prior,
                        filters=filters,
                        notes=extra,
                        profile=st.session_state.get("profile"),
                    ),
                )
            if reply["facts"]:
                scope_label = f"CGPA {low:g}–{high:g} · internships ≥ {filters['internships']} · projects ≥ {filters['projects']} · training {filters['training']} · split {filters['split']}"
                reply["facts"] = reply["facts"].replace(
                    "Active filters", scope_label, 1
                )
            output(reply)
        chat.append({"q": question, "result": reply})
        del chat[:-8]
else:
    hero(
        "DATA & METHODS",
        "What the model can tell you",
        "The public app uses the Campus Recruitment CSV dataset. It has no connection to a university’s private records.",
    )
    st.subheader("Held-out test results")
    for col, (name, value) in zip(st.columns(5), call("/metrics").items()):
        col.metric(name, f"{value:.4f}")
    st.write(
        "The app fits logistic regression with balanced class weights. Numeric features are standardized using training data only. The test set is used for evaluation."
    )
    st.dataframe(
        pd.DataFrame(
            {
                "Split": ["Train", "Validation", "Test"],
                "Source": [7225, 1275, 1500],
                "Cleaned": [7171, 1258, 1483],
            }
        ),
        hide_index=True,
    )
    st.write(
        "Identical feature sets with conflicting labels are excluded across splits. Exact copies keep the training row first, then validation, then test. This removes overlap but may discard genuinely different students with the same measured profile."
    )
    st.subheader("How answers are generated")
    st.write(
        "A LangGraph supervisor routes requests to a cohort analyst, a scenario coach and a search agent. Search ranks guide passages and optional notes using word and character similarity. The writer uses Qwen for open questions. It may make mistakes. Only recognised filters affect data calculations."
    )
    st.write(
        "The dataset cannot answer questions about salaries, specific companies, branch outcomes or hiring years. No private records, authentication tokens or live university systems are used."
    )
    st.markdown(
        f"[Dataset · CC0]({SOURCE})  ·  [Qwen model](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF)  ·  [Project source](https://github.com/VydLabs/CampusIQ-AI-Placement-Analytics)"
    )
