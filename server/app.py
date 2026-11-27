"""
duely backend: a small Flask API that stores assignments in SQLite.

Run it with:  python server/app.py
The React app (npm run dev) sends /api requests here through Vite's proxy.
After `npm run build`, this server also serves the built site from dist/.
"""

import re
import sqlite3
import time
import uuid
from datetime import date, timedelta
from pathlib import Path

from flask import Flask, g, jsonify, request, send_from_directory

HERE = Path(__file__).resolve().parent
DB_PATH = HERE / "duely.db"
DIST = HERE.parent / "dist"

COLORS = {"blue", "green", "amber", "red", "purple", "slate"}
NOTE_LIMIT = 20000
NAME_LIMIT = 200
ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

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
"""

app = Flask(__name__, static_folder=None)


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


def now_ms():
    return int(time.time() * 1000)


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
        "SELECT * FROM assignments ORDER BY due, created_at"
    ).fetchall()
    return jsonify([to_json(r) for r in rows])


@app.get("/api/assignments/<assignment_id>")
def get_assignment(assignment_id):
    row = find(assignment_id)
    if row is None:
        return jsonify({"error": "Assignment not found."}), 404
    return jsonify(to_json(row))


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
