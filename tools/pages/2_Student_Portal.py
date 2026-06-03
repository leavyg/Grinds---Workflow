#!/usr/bin/env python3
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent.parent))
from notion import get_active_students, get_all_sessions, LC_TOPICS

st.set_page_config(page_title="Student Progress", layout="centered")

PERF_EMOJI = {"Struggled": "🔴", "OK": "🟡", "Clicked": "🟢"}
OL_TOPICS = [
    "Algebra", "Functions & Graphs", "Trigonometry",
    "Coordinate Geometry – Line", "Coordinate Geometry – Circle",
    "Geometry & Proofs", "Sequences & Series", "Calculus – Differentiation",
    "Calculus – Integration", "Statistics", "Probability", "Financial Maths",
]


@st.cache_data(ttl=300)
def load_data():
    students = get_active_students()
    sessions = get_all_sessions()
    return students, sessions


students, sessions = load_data()
student_map = {s["name"]: s for s in students}

# ── Student selection ─────────────────────────────────────────────────────────

params = st.query_params
param_name = params.get("student", "")
matched = next((s for s in students if s["name"].lower() == param_name.lower()), None)

if matched:
    selected_name = matched["name"]
else:
    selected_name = st.selectbox("Select student", [s["name"] for s in students])

student = student_map[selected_name]
level = student.get("level") or "Higher Level"
topic_list = OL_TOPICS if level == "Ordinary Level" else LC_TOPICS
total_topics = len(topic_list)

# ── Filter sessions for this student ─────────────────────────────────────────

student_sessions = [s for s in sessions if s.get("student_id") == student["id"]]
df = pd.DataFrame(student_sessions)

st.title(f"{selected_name}'s Progress")
st.caption(f"{level}")

if df.empty:
    st.info("No sessions logged yet.")
    st.stop()

df["date"] = pd.to_datetime(df["date"])

# ── Headline stats ────────────────────────────────────────────────────────────

all_topics_covered = {t for row in student_sessions for t in row["topics"]}
covered_count = len(all_topics_covered & set(topic_list))
last_session = df["date"].max().strftime("%-d %b %Y")
pct = covered_count / total_topics

col1, col2, col3 = st.columns(3)
col1.metric("Topics Covered", f"{covered_count} of {total_topics}")
col2.metric("Sessions", len(df))
col3.metric("Last Session", last_session)

st.progress(pct, text=f"{pct:.0%} of syllabus covered")

# ── Topic Mastery ─────────────────────────────────────────────────────────────

st.subheader("Topic Mastery")

topic_rows = []
for topic in topic_list:
    topic_sessions = [s for s in student_sessions if topic in s["topics"]]
    if not topic_sessions:
        continue
    last_perf = next((s["performance"] for s in topic_sessions if s["performance"]), None)
    emoji = PERF_EMOJI.get(last_perf, "") if last_perf else ""
    topic_rows.append({
        "Topic": topic,
        "Times Covered": len(topic_sessions),
        "Last Performance": f"{emoji} {last_perf}" if last_perf else "—",
    })

if topic_rows:
    st.dataframe(pd.DataFrame(topic_rows), use_container_width=True, hide_index=True)
else:
    st.info("No topics logged yet.")

# ── Recent Sessions ───────────────────────────────────────────────────────────

st.subheader("Recent Sessions")

recent = df.sort_values("date", ascending=False).head(5)
recent_rows = []
for _, row in recent.iterrows():
    perf = row.get("performance")
    recent_rows.append({
        "Date": row["date"].strftime("%-d %b %Y"),
        "Topics": ", ".join(row["topics"]) if row["topics"] else "—",
        "Performance": f"{PERF_EMOJI.get(perf, '')} {perf}" if perf else "—",
        "Homework Set": row["homework_given"] or "—",
    })

st.dataframe(pd.DataFrame(recent_rows), use_container_width=True, hide_index=True)

# ── Homework ──────────────────────────────────────────────────────────────────

st.subheader("Homework")

hw_sessions = [s for s in student_sessions if s.get("homework_given")]
latest_hw = hw_sessions[0]["homework_given"] if hw_sessions else None

compliant = [s for s in student_sessions if s.get("prev_hw") in ("Yes", "Partial")]
assessed = [s for s in student_sessions if s.get("prev_hw") and s["prev_hw"] != "N/A"]
compliance_pct = round(len(compliant) / len(assessed) * 100) if assessed else None

if latest_hw:
    st.markdown(f"**Latest homework set:** {latest_hw}")
if compliance_pct is not None:
    st.markdown(f"**Homework completion rate:** {compliance_pct}% ({len(compliant)} of {len(assessed)} sessions)")
if not latest_hw and compliance_pct is None:
    st.info("No homework data logged yet.")
