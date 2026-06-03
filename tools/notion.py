#!/usr/bin/env python3
import os
import requests
from dotenv import load_dotenv

load_dotenv()

NOTION_TOKEN   = os.getenv("NOTION_TOKEN")
NOTION_VERSION = "2022-06-28"
NOTION_BASE    = "https://api.notion.com/v1"
STUDENTS_DB_ID = "3107310a7c4d80da905ff784b20ce1f7"
SESSIONS_DB_ID = "3107310a7c4d8091aed5d48f2dd65aae"

LC_TOPICS = [
    "Algebra",
    "Functions & Graphs",
    "Complex Numbers",
    "Trigonometry",
    "Coordinate Geometry – Line",
    "Coordinate Geometry – Circle",
    "Geometry & Proofs",
    "Sequences & Series",
    "Calculus – Differentiation",
    "Calculus – Integration",
    "Statistics",
    "Probability",
    "Financial Maths",
    "Vectors",
    "Number Theory",
]


def notion_headers():
    return {
        "Authorization": f"Bearer {NOTION_TOKEN}",
        "Notion-Version": NOTION_VERSION,
        "Content-Type": "application/json",
    }


def get_active_students():
    url = f"{NOTION_BASE}/databases/{STUDENTS_DB_ID}/query"
    payload = {"filter": {"property": "Active", "checkbox": {"equals": True}}}
    resp = requests.post(url, headers=notion_headers(), json=payload)
    resp.raise_for_status()
    students = []
    for r in resp.json()["results"]:
        props = r["properties"]
        name = props["Name"]["title"][0]["text"]["content"]

        level_prop = props.get("Level", {}).get("select")
        level = level_prop["name"] if level_prop else None

        rate_parts = props.get("Hourly Rate ", {}).get("rich_text", [])
        rate_raw = rate_parts[0]["text"]["content"] if rate_parts else ""
        try:
            hourly_rate = float("".join(c for c in rate_raw if c.isdigit() or c == "."))
        except ValueError:
            hourly_rate = None

        students.append({"id": r["id"], "name": name, "level": level, "hourly_rate": hourly_rate})
    return sorted(students, key=lambda s: s["name"])


def get_all_sessions():
    url = f"{NOTION_BASE}/databases/{SESSIONS_DB_ID}/query"
    payload = {
        "page_size": 100,
        "sorts": [{"property": "Date", "direction": "descending"}],
    }
    sessions = []
    while True:
        resp = requests.post(url, headers=notion_headers(), json=payload)
        resp.raise_for_status()
        data = resp.json()
        for r in data["results"]:
            props = r["properties"]
            relation = props.get("Student", {}).get("relation", [])
            student_id = relation[0]["id"] if relation else None
            date_val = props.get("Date", {}).get("date")
            topics = [t["name"] for t in props.get("Topic Worked On", {}).get("multi_select", [])]
            paid = props.get("Payment received ", {}).get("checkbox", False)

            prev_hw_prop = props.get("Previous HW Done?", {}).get("select")
            prev_hw = prev_hw_prop["name"] if prev_hw_prop else None

            hw_parts = props.get("Homework Given", {}).get("rich_text", [])
            homework_given = hw_parts[0]["text"]["content"] if hw_parts else None

            perf_prop = props.get("Session Performance", {}).get("select")
            performance = perf_prop["name"] if perf_prop else None

            sessions.append({
                "student_id": student_id,
                "date": date_val["start"] if date_val else None,
                "topics": topics,
                "paid": paid,
                "prev_hw": prev_hw,
                "homework_given": homework_given,
                "performance": performance,
            })
        if not data.get("has_more"):
            break
        payload["start_cursor"] = data["next_cursor"]
    return sessions


def create_session(student, session_date, topics, prev_hw, homework, notes, paid, payment_method, performance=None):
    title = f"{student['name']} - {session_date.strftime('%-d %b')}"
    properties = {
        "Session Title": {"title": [{"text": {"content": title}}]},
        "Student":       {"relation": [{"id": student["id"]}]},
        "Date":          {"date": {"start": session_date.strftime("%Y-%m-%d")}},
        "Payment received ": {"checkbox": paid},
    }
    if topics:
        properties["Topic Worked On"] = {"multi_select": [{"name": t} for t in topics]}
    if prev_hw and prev_hw != "N/A":
        properties["Previous HW Done?"] = {"select": {"name": prev_hw}}
    if homework:
        properties["Homework Given"] = {"rich_text": [{"text": {"content": homework}}]}
    if notes:
        properties["Session Notes"] = {"rich_text": [{"text": {"content": notes}}]}
    if paid and payment_method:
        properties["Payment Method "] = {"multi_select": [{"name": payment_method}]}
    if performance:
        properties["Session Performance"] = {"select": {"name": performance}}

    resp = requests.post(
        f"{NOTION_BASE}/pages",
        headers=notion_headers(),
        json={"parent": {"database_id": SESSIONS_DB_ID}, "properties": properties},
    )
    resp.raise_for_status()
    return resp.json()
