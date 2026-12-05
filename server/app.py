"""
duely backend: a small Flask API that stores assignments in SQLite.

Run it with:  python server/app.py
The React app (npm run dev) sends /api requests here through Vite's proxy.
After `npm run build`, this server also serves the built site from dist/.
Sorting, quotes, study guides and exports come from four microservices (see README).
"""

import json
import re
import sqlite3
import time
import urllib.error
import urllib.request
import uuid
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlencode

from flask import Flask, Response, g, jsonify, request, send_from_directory

HERE = Path(__file__).resolve().parent
DB_PATH = HERE / "duely.db"
DIST = HERE.parent / "dist"

COLORS = {"blue", "green", "amber", "red", "purple", "slate"}
NOTE_LIMIT = 20000
NAME_LIMIT = 200
ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

SORT_URL = "http://127.0.0.1:3000"
QUOTE_URL = "http://127.0.0.1:3001"
AI_URL = "http://127.0.0.1:3002"
EXPORT_URL = "http://127.0.0.1:3003"
EXPORT_FIELDS = ("name", "className", "due", "workOn", "hours", "done", "note")
EXPORT_TYPES = {"csv": "text/csv", "json": "application/json"}
LOG_LIMIT = 160
RESOURCE_TYPES = {"video", "article", "practice", "reference"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS assignments (
    id          TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    class_name  TEXT NOT NULL,
    color       TEXT NOT NULL,
    due         TEXT NOT NULL,      -- YYYY-MM-DD
    hours       REAL,               -- NULL when no estimate was given
    work_on     TEXT NOT NULL,      -- YYYY-MM-DD
    note        TEXT NOT NULL DEFAULT '',
    done        INTEGER NOT NULL DEFAULT 0,
    done_at     INTEGER,            -- ms since epoch, like Date.now()
    checked     INTEGER NOT NULL DEFAULT 0,
    created_at  INTEGER NOT NULL    -- ms since epoch
);

CREATE TABLE IF NOT EXISTS guides (
    assignment_id  TEXT PRIMARY KEY,
    guide          TEXT NOT NULL       -- JSON
);
"""

app = Flask(__name__, static_folder=None)
app.logger.setLevel("INFO")


# ---------- database ----------

def get_db():
    """One connection per request, closed in close_db."""
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(_error):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    with sqlite3.connect(DB_PATH) as db:
        db.executescript(SCHEMA)


def to_json(row):
    """A database row in the same shape the React app has always used."""
    return {
        "id": row["id"],
        "name": row["name"],
        "className": row["class_name"],
        "color": row["color"],
        "due": row["due"],
        "hours": row["hours"],
        "workOn": row["work_on"],
        "note": row["note"],
        "done": bool(row["done"]),
        "doneAt": row["done_at"],
        "checked": bool(row["checked"]),
        "createdAt": row["created_at"],
    }


def find(assignment_id):
    return get_db().execute(
        "SELECT * FROM assignments WHERE id = ?", (assignment_id,)
    ).fetchone()


def saved_guide(assignment_id):
    row = get_db().execute(
        "SELECT guide FROM guides WHERE assignment_id = ?", (assignment_id,)
    ).fetchone()
    return json.loads(row["guide"]) if row else None


def save_guide(assignment_id, guide):
    db = get_db()
    db.execute(
        "INSERT OR REPLACE INTO guides (assignment_id, guide) VALUES (?, ?)",
        (assignment_id, json.dumps(guide)),
    )
    db.commit()


def with_guide(assignment_id):
    """The assignment as JSON, with its study guide (or None) alongside."""
    return {**to_json(find(assignment_id)), "guide": saved_guide(assignment_id)}


def now_ms():
    return int(time.time() * 1000)


# ---------- microservices ----------

def call_service(url, payload=None, timeout=0.5, parse=True):
    """
    Returns (status, body). status is None when the service can't be reached.
    body is the JSON object sent back, or the text as it came when parse is False.
    """
    data = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    app.logger.info("request:  %s %s %s", req.get_method(), url, (data or b"").decode()[:LOG_LIMIT])
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            status, text = res.status, res.read().decode(errors="replace")
    except urllib.error.HTTPError as err:
        status, text = err.code, err.read().decode(errors="replace")
    except OSError:
        status, text = None, ""
    app.logger.info("response: %s %s", status or "no answer", " ".join(text[:LOG_LIMIT].split()))

    if not parse:
        return status, text
    try:
        body = json.loads(text)
    except ValueError:
        body = {}
    return status, body if isinstance(body, dict) else {}


def sort_by_due(items):
    """Soonest first. Only id and due are sent, to keep the request small."""
    if not items:
        return items

    status, body = call_service(f"{SORT_URL}/sortObjects", {
        "items": [{"id": a["id"], "due": a["due"]} for a in items],
        "sortBy": "due",
        "order": "asc",
    })
    if status != 200 or not isinstance(body.get("items"), list):
        app.logger.warning("Sorting service unavailable, sorting here instead.")
        return sorted(items, key=lambda a: a["due"])

    by_id = {a["id"]: a for a in items}
    return [by_id[entry["id"]] for entry in body["items"]]


def write_guide(name, class_name, due, note):
    """Asks the AI service for a study guide. Returns (guide, None) or (None, (error, status))."""
    text = "\n".join([
        f"Assignment: {name}",
        f"Class: {class_name}",
        f"Due: {due}",
        "",
        "Details:",
        note,
    ])
    status, body = call_service(f"{AI_URL}/study-guide", {"text": text}, timeout=100)
    if status is None:
        return None, ("The AI service isn't running.", 502)

    guide = clean_guide(body) if status == 200 else None
    if guide is None:
        error = body.get("error", "The AI service couldn't write the study guide.")
        return None, (error, status if status >= 400 else 502)
    return guide, None


# ---------- validation ----------

def is_date(value):
    if not isinstance(value, str) or not ISO_DATE.match(value):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def text_field(data, field, limit):
    value = data.get(field, "")
    if not isinstance(value, str):
        return None
    return value.strip()[:limit]


def clean_guide(data):
    """A study guide with only the fields duely keeps, or None if it isn't one."""
    if not isinstance(data, dict) or not isinstance(data.get("summary"), str):
        return None

    hours = data.get("estimatedHours")
    if isinstance(hours, bool) or not isinstance(hours, (int, float)) or not 0 < hours <= 100:
        hours = None
    else:
        hours = max(0.25, round(hours * 4) / 4)

    steps = data.get("steps") if isinstance(data.get("steps"), list) else []
    resources = data.get("resources") if isinstance(data.get("resources"), list) else []

    kept = []
    for r in resources[:20]:
        if not isinstance(r, dict) or not isinstance(r.get("title"), str) or not r["title"].strip():
            continue
        url = r.get("url") if isinstance(r.get("url"), str) else ""
        kept.append({
            "type": r.get("type") if r.get("type") in RESOURCE_TYPES else "reference",
            "title": r["title"].strip()[:NAME_LIMIT],
            "url": url.strip() if url.strip().startswith(("http://", "https://")) else "",
            "why": r["why"].strip()[:500] if isinstance(r.get("why"), str) else "",
        })

    return {
        "summary": data["summary"].strip()[:5000],
        "estimatedHours": hours,
        "steps": [s.strip()[:500] for s in steps[:30] if isinstance(s, str) and s.strip()],
        "resources": kept,
    }


def read_new_assignment(data):
    """Checks a POSTed assignment. Returns (fields, None) or (None, errors)."""
    errors = {}

    name = text_field(data, "name", NAME_LIMIT)
    if not name:
        errors["name"] = "Please give it a name."

    class_name = text_field(data, "className", NAME_LIMIT)
    if not class_name:
        errors["className"] = "Please say which class."

    due = data.get("due")
    if not is_date(due):
        errors["due"] = "Please pick a due date."

    # The work day is optional here and defaults to the day before it's due.
    work_on = data.get("workOn")
    if work_on in (None, "") and is_date(due):
        work_on = (date.fromisoformat(due) - timedelta(days=1)).isoformat()
    if not is_date(work_on):
        errors["workOn"] = "Please pick a day to work on it."
    elif is_date(due) and work_on > due:
        errors["workOn"] = "Pick a day on or before the due date."

    hours = data.get("hours")
    if hours is not None:
        if isinstance(hours, bool) or not isinstance(hours, (int, float)):
            errors["hours"] = "Use a number of hours, like 2 or 0.5."
        elif not 0 < hours <= 100:
            errors["hours"] = "Keep it between 0 and 100 hours."

    note = text_field(data, "note", NOTE_LIMIT)
    if note is None:
        errors["note"] = "The note should be text."

    color = data.get("color")
    if color not in COLORS:
        color = "blue"

    if errors:
        return None, errors

    return {
        "name": name,
        "class_name": class_name,
        "color": color,
        "due": due,
        "hours": hours,
        "work_on": work_on,
        "note": note,
    }, None


# ---------- routes ----------

@app.get("/api/assignments")
def list_assignments():
    rows = get_db().execute(
        "SELECT * FROM assignments ORDER BY created_at"
    ).fetchall()
    return jsonify(sort_by_due([to_json(r) for r in rows]))


@app.get("/api/assignments/<assignment_id>")
def get_assignment(assignment_id):
    row = find(assignment_id)
    if row is None:
        return jsonify({"error": "Assignment not found."}), 404
    return jsonify(with_guide(assignment_id))


@app.post("/api/assignments")
def add_assignment():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Send the assignment as JSON."}), 400

    fields, errors = read_new_assignment(data)
    if errors:
        return jsonify({"error": "Some fields need fixing.", "fields": errors}), 400

    assignment_id = str(uuid.uuid4())
    db = get_db()
    db.execute(
        """
        INSERT INTO assignments
            (id, name, class_name, color, due, hours, work_on, note, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            assignment_id,
            fields["name"],
            fields["class_name"],
            fields["color"],
            fields["due"],
            fields["hours"],
            fields["work_on"],
            fields["note"],
            now_ms(),
        ),
    )
    db.commit()

    guide = clean_guide(data.get("guide"))
    if guide is not None:
        save_guide(assignment_id, guide)
    return jsonify(to_json(find(assignment_id))), 201


@app.patch("/api/assignments/<assignment_id>")
def update_assignment(assignment_id):
    """Marks an assignment done/not done, or checks/unchecks its row."""
    if find(assignment_id) is None:
        return jsonify({"error": "Assignment not found."}), 404

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Send the changes as JSON."}), 400

    db = get_db()

    if "done" in data:
        if not isinstance(data["done"], bool):
            return jsonify({"error": "done should be true or false."}), 400
        done_at = now_ms() if data["done"] else None
        db.execute(
            "UPDATE assignments SET done = ?, done_at = ? WHERE id = ?",
            (int(data["done"]), done_at, assignment_id),
        )

    if "checked" in data:
        if not isinstance(data["checked"], bool):
            return jsonify({"error": "checked should be true or false."}), 400
        db.execute(
            "UPDATE assignments SET checked = ? WHERE id = ?",
            (int(data["checked"]), assignment_id),
        )

    db.commit()
    return jsonify(to_json(find(assignment_id)))


@app.post("/api/guide")
def preview_guide():
    """A study guide for an assignment that isn't saved yet, for the Add page."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Send the details as JSON."}), 400

    note = text_field(data, "note", NOTE_LIMIT)
    if not note:
        return jsonify({"error": "Add some details first, so there is something to build it from."}), 400

    guide, failed = write_guide(
        text_field(data, "name", NAME_LIMIT) or "Untitled",
        text_field(data, "className", NAME_LIMIT) or "",
        data.get("due") if is_date(data.get("due")) else "",
        note,
    )
    if failed:
        return jsonify({"error": failed[0]}), failed[1]
    return jsonify(guide)


@app.post("/api/assignments/<assignment_id>/guide")
def create_guide(assignment_id):
    """Has the AI service write the study guide. A blank time estimate is filled in from it."""
    row = find(assignment_id)
    if row is None:
        return jsonify({"error": "Assignment not found."}), 404
    if saved_guide(assignment_id) is not None:
        return jsonify(with_guide(assignment_id))
    if not row["note"]:
        return jsonify({"error": "This assignment has no details to build a guide from."}), 400

    guide, failed = write_guide(row["name"], row["class_name"], row["due"], row["note"])
    if failed:
        return jsonify({"error": failed[0]}), failed[1]

    save_guide(assignment_id, guide)
    if row["hours"] is None and guide["estimatedHours"]:
        db = get_db()
        db.execute(
            "UPDATE assignments SET hours = ? WHERE id = ?", (guide["estimatedHours"], assignment_id)
        )
        db.commit()
    return jsonify(with_guide(assignment_id))


@app.get("/api/quote")
def quote():
    tag = request.args.get("tag", "motivation")
    status, body = call_service(f"{QUOTE_URL}/quote?{urlencode({'tag': tag})}")
    if status is None or (status == 200 and "quote" not in body):
        return jsonify({"error": "The quote service isn't running."}), 502
    return jsonify(body), status


@app.get("/api/export")
def export_assignments():
    """Every assignment as a file to save. ?format=csv or json"""
    fmt = request.args.get("format", "csv").strip().lower()
    rows = get_db().execute(
        "SELECT * FROM assignments ORDER BY created_at"
    ).fetchall()
    assignments = sort_by_due([to_json(r) for r in rows])
    records = [{field: a[field] for field in EXPORT_FIELDS} for a in assignments]

    status, text = call_service(
        f"{EXPORT_URL}/export", {"records": records, "format": fmt}, timeout=5, parse=False
    )
    if status is None:
        return jsonify({"error": "The export service isn't running."}), 502
    if status != 200 or fmt not in EXPORT_TYPES:
        try:
            error = json.loads(text)["error"]
        except (ValueError, KeyError, TypeError):
            error = "The export service couldn't make the file."
        return jsonify({"error": error}), status if status >= 400 else 502

    return Response(text, mimetype=EXPORT_TYPES[fmt], headers={
        "Content-Disposition": f'attachment; filename="duely-assignments.{fmt}"',
    })


@app.get("/api/classes")
def known_classes():
    """Each class once, newest first, with the color it was last given."""
    rows = get_db().execute(
        "SELECT class_name, color FROM assignments ORDER BY created_at DESC"
    ).fetchall()

    classes = {}
    for row in rows:
        key = row["class_name"].lower()
        if key not in classes:
            classes[key] = {"name": row["class_name"], "color": row["color"]}
    return jsonify(list(classes.values()))


# ---------- the built React site (after npm run build) ----------

@app.get("/")
@app.get("/<path:path>")
def site(path=""):
    if path.startswith("api/"):
        return jsonify({"error": "No such API route."}), 404
    if not DIST.exists():
        return "Run `npm run build` first, or use `npm run dev` for development.", 404
    if path and (DIST / path).is_file():
        return send_from_directory(DIST, path)
    # Every other path is a React route like /add or /guide/123.
    return send_from_directory(DIST, "index.html")


init_db()

if __name__ == "__main__":
    app.run(port=5000, debug=True)
