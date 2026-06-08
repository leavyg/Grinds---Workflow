#!/usr/bin/env python3
import sys
from pathlib import Path
from datetime import date, timedelta

import pandas as pd
import plotly.express as px
import streamlit as st
from streamlit_autorefresh import st_autorefresh

sys.path.insert(0, str(Path(__file__).parent.parent))
from notion import get_active_students, get_all_sessions

st.set_page_config(page_title="Grinds Dashboard", layout="wide")

# Auto-refresh every 60 seconds
st_autorefresh(interval=60_000, key="dashboard_autorefresh")

st.markdown("""
<style>
    .metric-card { background: #F8FAFC; border-radius: 12px; padding: 20px 24px; border: 1px solid #E2E8F0; }
    .student-card { background: #FFFFFF; border-radius: 12px; padding: 20px; border: 1px solid #E2E8F0; margin-bottom: 4px; }
    .badge-hl { background: #DBEAFE; color: #1D4ED8; padding: 2px 10px; border-radius: 99px; font-size: 12px; font-weight: 600; }
    .badge-ol { background: #D1FAE5; color: #065F46; padding: 2px 10px; border-radius: 99px; font-size: 12px; font-weight: 600; }
    .section-title { font-size: 18px; font-weight: 700; color: #0F172A; margin: 28px 0 12px 0; }
    div[data-testid="stMetric"] { background: #F8FAFC; border-radius: 12px; padding: 16px 20px; border: 1px solid #E2E8F0; }
</style>
""", unsafe_allow_html=True)


@st.cache_data(ttl=60)
def load_data():
    students = get_active_students()
    sessions = get_all_sessions()
    return students, sessions


PERF_EMOJI = {"Struggled": "🔴", "OK": "🟡", "Clicked": "🟢"}

students, sessions = load_data()
student_map = {s["id"]: s for s in students}
rate_map = {s["name"]: s.get("hourly_rate") for s in students}

for s in sessions:
    student = student_map.get(s["student_id"], {})
    s["student_name"] = student.get("name", "Unknown")

df = pd.DataFrame(sessions)

title_col, btn_col = st.columns([6, 1])
with title_col:
    st.title("Dashboard")
with btn_col:
    st.write("")
    if st.button("↺ Refresh", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

if df.empty:
    st.info("No sessions logged yet.")
    st.stop()

df["date"] = pd.to_datetime(df["date"])
now = pd.Timestamp.now()
this_month = df[df["date"].dt.month == now.month]
last_month = df[df["date"].dt.month == (now - pd.DateOffset(months=1)).month]

# ── Headline Metrics ──────────────────────────────────────────────────────────

col1, col2, col3, col4 = st.columns(4)

with col1:
    st.metric("Active Students", len(students))

with col2:
    delta = len(this_month) - len(last_month)
    st.metric("Sessions This Month", len(this_month), delta=delta if delta else None)

with col3:
    earned = sum(
        (rate_map.get(r["student_name"]) or 0)
        for _, r in df[df["paid"]].iterrows()
    )
    st.metric("Total Earned", f"€{earned:,.0f}")

with col4:
    outstanding = sum(
        (rate_map.get(r["student_name"]) or 0)
        for _, r in df[~df["paid"]].iterrows()
    )
    st.metric("Outstanding", f"€{outstanding:,.0f}", delta=f"-€{outstanding:,.0f}" if outstanding else None,
              delta_color="inverse")

# ── Student Overview ──────────────────────────────────────────────────────────

st.markdown('<p class="section-title">Student Overview</p>', unsafe_allow_html=True)

student_sessions = {s["name"]: [] for s in students}
for _, row in df.iterrows():
    if row["student_name"] in student_sessions:
        student_sessions[row["student_name"]].append(row)

cols = st.columns(3)
for i, student in enumerate(students):
    name = student["name"]
    level = student.get("level") or "Higher Level"
    sessions_list = student_sessions.get(name, [])
    total_sessions = len(sessions_list)

    topics_total = 15 if "Higher" in level else 12
    all_topics = {t for s in sessions_list for t in s["topics"]}
    topics_covered = len(all_topics)
    topic_pct = topics_covered / topics_total

    last_date = max((s["date"] for s in sessions_list), default=None)
    last_date_str = last_date.strftime("%-d %b %Y") if last_date is not None else "No sessions"

    unpaid = sum(1 for s in sessions_list if not s["paid"])
    last_perf = next((s["performance"] for s in sessions_list if s.get("performance")), None)

    badge = f'<span class="badge-hl">HL</span>' if "Higher" in level else f'<span class="badge-ol">OL</span>'
    perf_html = f' &nbsp;{PERF_EMOJI.get(last_perf, "")} {last_perf}' if last_perf else ""
    payment_html = f'<span style="color:#EF4444">⚠️ {unpaid} unpaid</span>' if unpaid else '<span style="color:#10B981">✓ Paid up</span>'

    with cols[i % 3]:
        st.markdown(f"""
        <div class="student-card">
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:8px">
                <span style="font-size:16px; font-weight:700">{name}</span>
                {badge}
            </div>
            <div style="color:#64748B; font-size:13px; margin-bottom:12px">
                Last session: {last_date_str} &nbsp;·&nbsp; {total_sessions} sessions total{perf_html}
            </div>
            <div style="margin-bottom:6px">
                <div style="display:flex; justify-content:space-between; font-size:12px; color:#64748B; margin-bottom:4px">
                    <span>Syllabus coverage</span>
                    <span>{topics_covered}/{topics_total} topics</span>
                </div>
            </div>
            <div style="color:#64748B; font-size:13px; margin-top:8px">{payment_html}</div>
        </div>
        """, unsafe_allow_html=True)
        st.progress(topic_pct)

# ── Revenue ───────────────────────────────────────────────────────────────────

st.markdown('<p class="section-title">Revenue</p>', unsafe_allow_html=True)

revenue_rows = []
for student in students:
    name = student["name"]
    rate = student.get("hourly_rate")
    if not rate:
        continue
    s_list = student_sessions.get(name, [])
    paid_n = sum(1 for s in s_list if s["paid"])
    unpaid_n = sum(1 for s in s_list if not s["paid"])
    revenue_rows.append({
        "Student": name,
        "Paid": paid_n * rate,
        "Outstanding": unpaid_n * rate,
    })

if revenue_rows:
    rev_df = pd.DataFrame(revenue_rows)

    chart_data = rev_df.melt(id_vars="Student", var_name="Type", value_name="Amount")
    chart_data = chart_data[chart_data["Amount"] > 0]

    if not chart_data.empty:
        fig = px.bar(
            chart_data,
            x="Amount",
            y="Student",
            color="Type",
            orientation="h",
            color_discrete_map={"Paid": "#2563EB", "Outstanding": "#F59E0B"},
            labels={"Amount": "Amount (€)", "Student": ""},
            height=max(200, len(revenue_rows) * 55),
        )
        fig.update_layout(
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, title=None),
            margin=dict(l=0, r=0, t=40, b=0),
            plot_bgcolor="rgba(0,0,0,0)",
            paper_bgcolor="rgba(0,0,0,0)",
        )
        fig.update_xaxes(tickprefix="€", gridcolor="#E2E8F0")
        fig.update_yaxes(gridcolor="rgba(0,0,0,0)")
        st.plotly_chart(fig, use_container_width=True)

    rev_table = rev_df.copy()
    rev_table["Paid"] = rev_table["Paid"].apply(lambda x: f"€{x:,.0f}")
    rev_table["Outstanding"] = rev_table["Outstanding"].apply(lambda x: f"€{x:,.0f}" if x else "—")
    st.dataframe(rev_table, use_container_width=True, hide_index=True)

# ── Recent Sessions ───────────────────────────────────────────────────────────

st.markdown('<p class="section-title">Recent Sessions</p>', unsafe_allow_html=True)

recent = df.head(8).copy()
recent_rows = []
for _, row in recent.iterrows():
    p = row.get("performance")
    recent_rows.append({
        "Date": row["date"].strftime("%-d %b"),
        "Student": row["student_name"],
        "Topics": ", ".join(row["topics"]) if row["topics"] else "—",
        "Performance": f"{PERF_EMOJI.get(p, '')} {p}" if p else "—",
        "Homework Set": row["homework_given"] or "—",
    })

st.dataframe(pd.DataFrame(recent_rows), use_container_width=True, hide_index=True)

# ── Homework Compliance ───────────────────────────────────────────────────────

st.markdown('<p class="section-title">Homework Compliance</p>', unsafe_allow_html=True)

hw_df = df[df["prev_hw"].notna() & (df["prev_hw"] != "N/A")].copy()
if hw_df.empty:
    st.info("No homework data logged yet.")
else:
    hw_rows = []
    for name, group in hw_df.groupby("student_name"):
        total = len(group)
        yes = int((group["prev_hw"] == "Yes").sum())
        partial = int((group["prev_hw"] == "Partial").sum())
        pct = round((yes + partial) / total * 100)
        tier = "Good (≥75%)" if pct >= 75 else "OK (≥50%)" if pct >= 50 else "Needs attention"
        hw_rows.append({"Student": name, "Compliance %": pct, "Rating": tier,
                        "Yes": yes, "Partial": partial,
                        "No": int((group["prev_hw"] == "No").sum()), "Total": total})

    hw_chart_df = pd.DataFrame(hw_rows)
    fig_hw = px.bar(
        hw_chart_df,
        x="Compliance %",
        y="Student",
        color="Rating",
        orientation="h",
        color_discrete_map={
            "Good (≥75%)": "#10B981",
            "OK (≥50%)": "#F59E0B",
            "Needs attention": "#EF4444",
        },
        range_x=[0, 100],
        labels={"Student": ""},
        height=max(200, len(hw_rows) * 55),
        custom_data=["Yes", "Partial", "No"],
    )
    fig_hw.update_traces(
        hovertemplate="<b>%{y}</b><br>Compliance: %{x}%<br>Yes: %{customdata[0]}  Partial: %{customdata[1]}  No: %{customdata[2]}<extra></extra>"
    )
    fig_hw.update_layout(
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, title=None),
        margin=dict(l=0, r=0, t=40, b=0),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
    )
    fig_hw.update_xaxes(ticksuffix="%", gridcolor="#E2E8F0")
    fig_hw.update_yaxes(gridcolor="rgba(0,0,0,0)")
    st.plotly_chart(fig_hw, use_container_width=True)
