#!/usr/bin/env python3
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent.parent))
from notion import get_active_students, get_all_sessions

st.set_page_config(page_title="Grinds Dashboard", layout="wide")
st.title("Dashboard")

PERF_EMOJI = {"Struggled": "🔴", "OK": "🟡", "Clicked": "🟢"}


@st.cache_data(ttl=300)
def load_data():
    students = get_active_students()
    sessions = get_all_sessions()
    return students, sessions


students, sessions = load_data()
student_map = {s["id"]: s for s in students}

for s in sessions:
    student = student_map.get(s["student_id"], {})
    s["student_name"] = student.get("name", "Unknown")

df = pd.DataFrame(sessions)

if df.empty:
    st.info("No sessions logged yet.")
    st.stop()

df["date"] = pd.to_datetime(df["date"])

# ── Student Summary ───────────────────────────────────────────────────────────

st.subheader("Student Summary")

summary = (
    df.groupby("student_name")
    .agg(
        Sessions=("date", "count"),
        Last_Session=("date", "max"),
        Unpaid=("paid", lambda x: (~x).sum()),
    )
    .reset_index()
    .rename(columns={"student_name": "Student", "Last_Session": "Last Session"})
    .sort_values("Last Session", ascending=False)
)
summary["Last Session"] = summary["Last Session"].dt.strftime("%-d %b %Y")
summary["Unpaid"] = summary["Unpaid"].apply(lambda x: f"⚠️ {int(x)}" if x > 0 else "✓")
st.dataframe(summary, use_container_width=True, hide_index=True)

# ── Revenue ───────────────────────────────────────────────────────────────────

st.subheader("Revenue")

rate_map = {s["name"]: s.get("hourly_rate") for s in students}
has_rates = any(v is not None for v in rate_map.values())

if not has_rates:
    st.info("Add hourly rates to student profiles in Notion to see revenue figures.")
else:
    revenue_rows = []
    for name, group in df.groupby("student_name"):
        rate = rate_map.get(name)
        if rate is None:
            continue
        paid_count = int(group["paid"].sum())
        unpaid_count = int((~group["paid"]).sum())
        revenue_rows.append({
            "Student": name,
            "Rate (€/hr)": f"€{rate:.0f}",
            "Paid Sessions": paid_count,
            "Earned (€)": f"€{paid_count * rate:.0f}",
            "Unpaid Sessions": unpaid_count,
            "Outstanding (€)": f"€{unpaid_count * rate:.0f}" if unpaid_count else "—",
        })

    rev_df = pd.DataFrame(revenue_rows)
    st.dataframe(rev_df, use_container_width=True, hide_index=True)

# ── Homework Compliance ───────────────────────────────────────────────────────

st.subheader("Homework Compliance")

hw_df = df[df["prev_hw"].notna() & (df["prev_hw"] != "N/A")].copy()

if hw_df.empty:
    st.info("No homework compliance data logged yet.")
else:
    hw_summary = []
    for name, group in hw_df.groupby("student_name"):
        total = len(group)
        yes = int((group["prev_hw"] == "Yes").sum())
        partial = int((group["prev_hw"] == "Partial").sum())
        no = int((group["prev_hw"] == "No").sum())
        pct = round((yes + partial) / total * 100) if total else 0
        hw_summary.append({
            "Student": name,
            "Yes": yes,
            "Partial": partial,
            "No": no,
            "Compliance": f"{pct}%",
            "Flag": "⚠️" if pct < 50 else "",
        })

    hw_df_out = pd.DataFrame(hw_summary).sort_values("Compliance")
    st.dataframe(hw_df_out, use_container_width=True, hide_index=True)

# ── Topic Coverage ────────────────────────────────────────────────────────────

st.subheader("Topic Coverage")

topics_rows = [
    {"student_name": row["student_name"], "topic": topic}
    for _, row in df.iterrows()
    for topic in row["topics"]
]

if topics_rows:
    topics_df = pd.DataFrame(topics_rows)
    pivot = topics_df.groupby(["student_name", "topic"]).size().unstack(fill_value=0)
    pivot_display = pivot.map(lambda x: f"✓ ×{x}" if x > 1 else ("✓" if x == 1 else ""))
    pivot_display.index.name = "Student"
    st.dataframe(pivot_display, use_container_width=True)
else:
    st.info("No topics logged yet.")

# ── Recent Sessions ───────────────────────────────────────────────────────────

st.subheader("Recent Sessions")

recent = df.head(10).copy()
recent["Performance"] = recent["performance"].map(lambda p: f"{PERF_EMOJI.get(p, '')} {p}" if p else "—")
recent["Topics"] = recent["topics"].map(lambda t: ", ".join(t) if t else "—")
recent["Homework Set"] = recent["homework_given"].fillna("—")
recent["Date"] = recent["date"].dt.strftime("%-d %b")

st.dataframe(
    recent[["Date", "student_name", "Topics", "Performance", "Homework Set"]].rename(
        columns={"student_name": "Student"}
    ),
    use_container_width=True,
    hide_index=True,
)
