"""
RoadCare Mock API
-----------------
نسخة وهمية من الـ API بتلتزم بالعقد (docs/API_CONTRACT.md).
الهدف: فريق الـ Frontend يشتغل فوراً من غير ما يستنى الـ Backend أو الموديل.
البيانات في الذاكرة بس، وبتضيع لما السيرفر يقفل.
"""
import random
from datetime import datetime, timedelta
from typing import Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

app = FastAPI(title="RoadCare Mock API")

# بنسمح للـ Frontend يكلم الـ API من أي مكان (للتطوير بس)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

VALID_STATUSES = ["new", "confirmed", "in_progress", "resolved", "rejected"]

# الانتقالات المسموحة بين الحالات
ALLOWED_TRANSITIONS = {
    "new": ["confirmed", "rejected"],
    "confirmed": ["in_progress", "rejected"],
    "in_progress": ["resolved"],
    "resolved": [],
    "rejected": [],
}


def _seed():
    """بيانات تجريبية حوالين طنطا"""
    base = datetime(2026, 12, 1, 9, 0, 0)
    rows = [
        ("pothole", 0.93, "high", 82, "new", 30.7865, 31.0004, 3),
        ("crack", 0.81, "low", 35, "new", 30.7910, 30.9950, 1),
        ("pothole", 0.88, "medium", 60, "confirmed", 30.7800, 31.0100, 2),
        ("pothole", 0.95, "high", 90, "in_progress", 30.7770, 30.9990, 5),
        ("crack", 0.76, "medium", 48, "resolved", 30.7950, 31.0050, 1),
    ]
    reports = []
    for i, (dt, conf, sev, score, st, lat, lng, cnt) in enumerate(rows, start=1):
        reports.append({
            "id": i,
            "tracking_code": f"RC-{i:06d}",
            "damage_type": dt,
            "confidence": conf,
            "severity": sev,
            "priority_score": score,
            "status": st,
            "lat": lat,
            "lng": lng,
            "image_url": f"/images/rc-{i:06d}.jpg",
            "after_image_url": f"/images/rc-{i:06d}-after.jpg" if st == "resolved" else None,
            "reports_count": cnt,
            "created_at": (base + timedelta(days=i)).isoformat(),
        })
    return reports


REPORTS = _seed()


class StatusUpdate(BaseModel):
    status: str


@app.get("/")
def root():
    return {"service": "RoadCare Mock API", "docs": "/docs"}


@app.post("/predict")
async def predict(image: UploadFile = File(...)):
    """موديل وهمي: بيرجّع نتيجة عشوائية. فريق AI هيستبدله بالـ CNN الحقيقي."""
    await image.read()
    damage = random.choice(["pothole", "crack"])
    return {
        "damage_type": damage,
        "confidence": round(random.uniform(0.7, 0.98), 2),
        "bbox": [120, 80, 340, 260],
    }


@app.post("/reports", status_code=201)
async def create_report(
    image: UploadFile = File(...),
    lat: float = Form(...),
    lng: float = Form(...),
):
    await image.read()
    new_id = len(REPORTS) + 1
    damage = random.choice(["pothole", "crack"])
    severity = "high" if damage == "pothole" else "low"
    report = {
        "id": new_id,
        "tracking_code": f"RC-{new_id:06d}",
        "damage_type": damage,
        "confidence": round(random.uniform(0.7, 0.98), 2),
        "severity": severity,
        "priority_score": random.randint(20, 95),
        "status": "new",
        "lat": lat,
        "lng": lng,
        "image_url": f"/images/rc-{new_id:06d}.jpg",
        "after_image_url": None,
        "reports_count": 1,
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }
    REPORTS.append(report)
    return report


@app.get("/reports")
def list_reports(status: Optional[str] = None):
    if status is not None and status not in VALID_STATUSES:
        raise HTTPException(400, f"status لازم يكون واحد من: {VALID_STATUSES}")
    items = REPORTS if status is None else [r for r in REPORTS if r["status"] == status]
    return sorted(items, key=lambda r: r["priority_score"], reverse=True)


@app.get("/reports/{tracking_code}")
def get_report(tracking_code: str):
    for r in REPORTS:
        if r["tracking_code"] == tracking_code:
            return r
    raise HTTPException(404, "رقم المتابعة غير موجود")


@app.patch("/reports/{report_id}/status")
def update_status(report_id: int, body: StatusUpdate):
    if body.status not in VALID_STATUSES:
        raise HTTPException(400, f"status لازم يكون واحد من: {VALID_STATUSES}")
    for r in REPORTS:
        if r["id"] == report_id:
            if body.status not in ALLOWED_TRANSITIONS[r["status"]]:
                raise HTTPException(
                    409, f"مينفعش الانتقال من {r['status']} إلى {body.status}"
                )
            r["status"] = body.status
            return r
    raise HTTPException(404, "البلاغ غير موجود")


@app.get("/stats")
def stats():
    by_status, by_type = {}, {}
    for r in REPORTS:
        by_status[r["status"]] = by_status.get(r["status"], 0) + 1
        by_type[r["damage_type"]] = by_type.get(r["damage_type"], 0) + 1
    return {
        "total": len(REPORTS),
        "by_status": by_status,
        "by_type": by_type,
        "avg_resolution_hours": 36.5,  # قيمة ثابتة في الـ Mock
    }