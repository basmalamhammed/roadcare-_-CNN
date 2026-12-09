import math
import os
import sqlite3
import uuid
from datetime import datetime
from typing import Optional

import httpx
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

AI_URL = "http://127.0.0.1:8001/predict"
BASE = os.path.dirname(os.path.abspath(__file__))
IMG_DIR = os.path.join(BASE, "images")
DB_PATH = os.path.join(BASE, "roadcare.db")
os.makedirs(IMG_DIR, exist_ok=True)


def find_frontend():
    """frontend/ next to main.py, or next to its parent folder."""
    for candidate in (
        os.path.join(BASE, "frontend"),
        os.path.join(os.path.dirname(BASE), "frontend"),
        BASE,
    ):
        if os.path.isfile(os.path.join(candidate, "citizen.html")):
            return candidate
    return BASE


FRONTEND = find_frontend()

DUP_RADIUS_M = 30

VALID_STATUSES = ["new", "confirmed", "in_progress", "resolved", "rejected"]
ALLOWED_TRANSITIONS = {
    "new": ["confirmed", "rejected"],
    "confirmed": ["in_progress", "rejected"],
    "in_progress": ["resolved"],
    "resolved": [],
    "rejected": [],
}

app = FastAPI(title="RoadCare API")
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"]
)
app.mount("/images", StaticFiles(directory=IMG_DIR), name="images")
app.mount("/static", StaticFiles(directory=FRONTEND), name="static")


def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with db() as c:
        c.execute(
            """CREATE TABLE IF NOT EXISTS reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tracking_code TEXT,
                damage_type TEXT,
                confidence REAL,
                severity TEXT,
                priority_score INTEGER,
                status TEXT,
                lat REAL,
                lng REAL,
                image_url TEXT,
                after_image_url TEXT,
                reports_count INTEGER,
                created_at TEXT,
                resolved_at TEXT
            )"""
        )


init_db()


def to_dict(row):
    d = dict(row)
    d.pop("resolved_at", None)
    return d


def haversine(lat1, lng1, lat2, lng2):
    r = 6371000
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def calc_priority(damage_type, confidence, count):
    base = 50 if damage_type == "pothole" else 25
    score = base + min(count - 1, 5) * 8 + confidence * 10
    return min(int(score), 100)


def calc_severity(score):
    return "high" if score >= 70 else "medium" if score >= 40 else "low"


class StatusUpdate(BaseModel):
    status: str


@app.get("/health")
def root():
    return {"service": "RoadCare API", "docs": "/docs"}


@app.post("/reports", status_code=201)
async def create_report(
    image: UploadFile = File(...),
    lat: float = Form(...),
    lng: float = Form(...),
):
    data = await image.read()

    try:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(
                AI_URL, files={"image": (image.filename, data, image.content_type)}
            )
        resp.raise_for_status()
        pred = resp.json()
    except Exception as e:
        raise HTTPException(503, f"AI service error: {type(e).__name__}: {e}")

    if pred["damage_type"] == "none":
        raise HTTPException(422, "No pothole or crack detected in the image")

    dtype, conf = pred["damage_type"], pred["confidence"]

    with db() as c:
        open_rows = c.execute(
            "SELECT * FROM reports WHERE damage_type=? AND status IN ('new','confirmed','in_progress')",
            (dtype,),
        ).fetchall()
        for row in open_rows:
            if haversine(lat, lng, row["lat"], row["lng"]) <= DUP_RADIUS_M:
                count = row["reports_count"] + 1
                score = calc_priority(dtype, max(conf, row["confidence"]), count)
                c.execute(
                    "UPDATE reports SET reports_count=?, priority_score=?, severity=? WHERE id=?",
                    (count, score, calc_severity(score), row["id"]),
                )
                return to_dict(
                    c.execute("SELECT * FROM reports WHERE id=?", (row["id"],)).fetchone()
                )

        fname = f"{uuid.uuid4().hex}.jpg"
        with open(os.path.join(IMG_DIR, fname), "wb") as f:
            f.write(data)

        score = calc_priority(dtype, conf, 1)
        cur = c.execute(
            """INSERT INTO reports (damage_type, confidence, severity, priority_score,
               status, lat, lng, image_url, after_image_url, reports_count, created_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (dtype, conf, calc_severity(score), score, "new", lat, lng,
             f"/images/{fname}", None, 1, datetime.now().isoformat(timespec="seconds")),
        )
        new_id = cur.lastrowid
        c.execute(
            "UPDATE reports SET tracking_code=? WHERE id=?", (f"RC-{new_id:06d}", new_id)
        )
        return to_dict(c.execute("SELECT * FROM reports WHERE id=?", (new_id,)).fetchone())


@app.get("/reports")
def list_reports(status: Optional[str] = None):
    if status is not None and status not in VALID_STATUSES:
        raise HTTPException(400, f"status must be one of: {VALID_STATUSES}")
    with db() as c:
        if status:
            rows = c.execute(
                "SELECT * FROM reports WHERE status=? ORDER BY priority_score DESC", (status,)
            ).fetchall()
        else:
            rows = c.execute("SELECT * FROM reports ORDER BY priority_score DESC").fetchall()
    return [to_dict(r) for r in rows]


@app.get("/reports/{tracking_code}")
def get_report(tracking_code: str):
    with db() as c:
        row = c.execute(
            "SELECT * FROM reports WHERE tracking_code=?", (tracking_code,)
        ).fetchone()
    if not row:
        raise HTTPException(404, "Tracking code not found")
    return to_dict(row)


@app.patch("/reports/{report_id}/status")
def update_status(report_id: int, body: StatusUpdate):
    if body.status not in VALID_STATUSES:
        raise HTTPException(400, f"status must be one of: {VALID_STATUSES}")
    with db() as c:
        row = c.execute("SELECT * FROM reports WHERE id=?", (report_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Report not found")
        if body.status not in ALLOWED_TRANSITIONS[row["status"]]:
            raise HTTPException(
                409, f"Cannot transition from {row['status']} to {body.status}"
            )
        resolved_at = (
            datetime.now().isoformat(timespec="seconds") if body.status == "resolved" else None
        )
        c.execute(
            "UPDATE reports SET status=?, resolved_at=? WHERE id=?",
            (body.status, resolved_at, report_id),
        )
        return to_dict(c.execute("SELECT * FROM reports WHERE id=?", (report_id,)).fetchone())


@app.get("/stats")
def stats():
    with db() as c:
        rows = c.execute("SELECT * FROM reports").fetchall()
    by_status, by_type, hours = {}, {}, []
    for r in rows:
        by_status[r["status"]] = by_status.get(r["status"], 0) + 1
        by_type[r["damage_type"]] = by_type.get(r["damage_type"], 0) + 1
        if r["resolved_at"]:
            delta = datetime.fromisoformat(r["resolved_at"]) - datetime.fromisoformat(r["created_at"])
            hours.append(delta.total_seconds() / 3600)
    return {
        "total": len(rows),
        "by_status": by_status,
        "by_type": by_type,
        "avg_resolution_hours": round(sum(hours) / len(hours), 1) if hours else 0,
    }


# ---------------------------------------------------------------------------
# frontend pages
# ---------------------------------------------------------------------------

@app.get("/", include_in_schema=False)
def citizen_page():
    return FileResponse(os.path.join(FRONTEND, "citizen.html"))


@app.get("/dashboard", include_in_schema=False)
def dashboard_page():
    return FileResponse(os.path.join(FRONTEND, "dashboard.html"))
