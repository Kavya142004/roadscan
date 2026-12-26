"""Demo data. The photos are real test photos, and the network looks at each of them here."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy.orm import Session

from app.api.scans import make_scan
from app.core.security import hash_password
from app.db.models import User
from app.services.hazards import add_event, connect

DATA = Path(__file__).parent / "data"
ACCOUNTS = (
    ("citizen@example.com", "Asha Rao", "citizen"),
    ("citizen2@example.com", "Kabir Das", "citizen"),
    ("engineer@example.com", "Meera Iyer", "engineer"),
    ("admin@example.com", "Dev Admin", "admin"),
)


def run(db: Session, password: str) -> list[str]:
    users = [
        User(email=email, full_name=name, role=role, password_hash=hash_password(password))
        for email, name, role in ACCOUNTS
    ]
    db.add_all(users)
    db.flush()
    citizens, engineer = users[:2], users[2]
    now = datetime.now(UTC)

    def scan(name: str, days: int, user: User, place: dict, **values):
        photo = (DATA / "photos" / f"{name}.jpg").read_bytes()
        at = now - timedelta(days=days, minutes=37 * len(name) % 600)
        return make_scan(photo, user_id=user.id, created_at=at, **place, **values)

    for number, entry in enumerate(json.loads((DATA / "demo.json").read_text())):
        place = {"latitude": entry["latitude"], "longitude": entry["longitude"]}
        hazard = None
        for i, (name, days) in enumerate(entry["photos"]):
            user = citizens[(number + i) % 2]
            hazard = connect(db, scan(name, days, user, place), user) or hazard
            db.flush()
        status = entry.get("status", "open")
        if status != "open":
            hazard.status = "planned"
            days = entry["photos"][-1][1] - 5
            add_event(hazard, engineer, "Repair planned", now - timedelta(days=days))
        if status == "repaired":
            name, days = entry["repair"]
            photo = scan(name, days, engineer, place, after_repair=True)
            hazard.scans.append(photo)
            hazard.status = "repaired"
            add_event(hazard, engineer, "Repaired, photo checked", photo.created_at)
    db.commit()
    return [f"{email}" for email, _, _ in ACCOUNTS]
