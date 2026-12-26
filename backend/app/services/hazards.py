"""Rules for damaged places: which photos belong together and what is urgent."""

import math
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Hazard, HazardEvent, Scan, User

SAME_PLACE = 20  # metres
DAMAGED = 8  # from this score on, a photo makes a hazard
DANGEROUS = 50
DEGREE = 111_320  # metres in one degree of latitude


def level(score: int) -> str:
    if score < DAMAGED:
        return "good"
    return "low" if score < 25 else "medium" if score < DANGEROUS else "high"


def distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Metres between two places. Exact enough for short distances."""
    east = (lon2 - lon1) * math.cos(math.radians((lat1 + lat2) / 2))
    return math.hypot(lat2 - lat1, east) * DEGREE


def find_hazard(db: Session, latitude: float, longitude: float) -> Hazard | None:
    """The nearest hazard that is not repaired. The index makes a small box fast."""
    box = 2 * SAME_PLACE / DEGREE
    near = db.scalars(
        select(Hazard).where(
            Hazard.status != "repaired",
            Hazard.latitude.between(latitude - box, latitude + box),
            Hazard.longitude.between(longitude - 2 * box, longitude + 2 * box),
        )
    ).all()
    near = [(distance(latitude, longitude, h.latitude, h.longitude), h) for h in near]
    metres, hazard = min(near, key=lambda pair: pair[0], default=(math.inf, None))
    return hazard if metres <= SAME_PLACE else None


def measure_growth(scans: list[Scan]) -> float:
    """Points per 30 days between the first and the newest photo. Needs at least a week."""
    first, last = min(scans, key=when), max(scans, key=when)
    days = (when(last) - when(first)) / timedelta(days=1)
    return round((last.score - first.score) / days * 30, 1) if days >= 7 else 0.0


def when(scan: Scan) -> datetime:
    return scan.created_at


def days_until_dangerous(score: int, growth: float) -> int | None:
    """If the damage keeps growing at the same speed. None: already dangerous or not growing."""
    if score >= DANGEROUS or growth < 1:
        return None
    return math.ceil((DANGEROUS - score) / growth * 30)


def rate_priority(score: int, growth: float, people: int) -> int:
    """Damage first, then how fast it grows and how many people reported it."""
    return min(100, round(0.7 * score + 0.5 * min(max(growth, 0), 40) + 2 * min(people - 1, 5)))


def update_hazard(hazard: Hazard) -> None:
    scans = [s for s in hazard.scans if not s.after_repair]
    if scans:
        newest = max(scans, key=when)
        hazard.score, hazard.potholes = newest.score, newest.potholes
        hazard.growth = measure_growth(scans)
        people = len({s.user_id for s in scans})
        hazard.priority = rate_priority(hazard.score, hazard.growth, people)


def add_event(hazard: Hazard, actor: User | None, text: str, at: datetime | None = None) -> None:
    hazard.events.append(
        HazardEvent(actor_id=actor.id if actor else None, text=text,
                    created_at=at or datetime.now(UTC))
    )  # fmt: skip


def connect(db: Session, scan: Scan, user: User) -> Hazard | None:
    """Puts a new photo to the hazard at the same place or starts a new one."""
    if scan.latitude is None or scan.score < DAMAGED:
        return None
    hazard = find_hazard(db, scan.latitude, scan.longitude)
    if hazard is None:
        hazard = Hazard(latitude=scan.latitude, longitude=scan.longitude, status="open",
                        score=scan.score, potholes=scan.potholes, growth=0, priority=0,
                        created_at=scan.created_at)  # fmt: skip
        db.add(hazard)
        add_event(hazard, user, "Reported", scan.created_at)
    else:
        add_event(hazard, user, "New photo", scan.created_at)
    hazard.scans.append(scan)
    update_hazard(hazard)
    return hazard
