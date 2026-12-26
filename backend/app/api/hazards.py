import csv
import io
import uuid
from datetime import datetime
from typing import Literal

from flask import Blueprint, Response, g, jsonify
from pydantic import BaseModel, computed_field
from sqlalchemy import select

from app.api.deps import login_required, read_body, read_query
from app.api.scans import ScanOut, make_scan, read_file
from app.api.schemas import ApiModel
from app.core.errors import Conflict, Forbidden, NotFound
from app.db.models import STATES, Hazard, User
from app.db.session import get_db
from app.services.audit import add_audit_log
from app.services.hazards import DAMAGED, add_event, days_until_dangerous, level
from app.services.notifications import notify

bp = Blueprint("hazards", __name__)


class HazardFilter(BaseModel):
    status: Literal[STATES] | None = None


class HazardOut(ApiModel):
    id: uuid.UUID
    latitude: float
    longitude: float
    status: str
    score: int
    potholes: int
    growth: float
    priority: int
    created_at: datetime

    @computed_field
    @property
    def level(self) -> str:
        return level(self.score)

    @computed_field
    @property
    def days_until_dangerous(self) -> int | None:
        return days_until_dangerous(self.score, self.growth) if self.status == "open" else None


class EventOut(ApiModel):
    id: uuid.UUID
    text: str
    created_at: datetime


class HazardDetail(HazardOut):
    scans: list[ScanOut]
    events: list[EventOut]


class StatusIn(BaseModel):
    status: Literal["open", "planned"]


def road_office_only() -> None:
    if g.user.role == "citizen":
        raise Forbidden("Only the road office can do this.")


def get_hazard(hazard_id: uuid.UUID) -> Hazard:
    hazard = get_db().get(Hazard, hazard_id)
    if hazard is None:
        raise NotFound("Hazard not found.")
    return hazard


def show(hazard: Hazard) -> dict:
    """Citizens see the hazard, but only their own photos."""
    result = HazardDetail.model_validate(hazard)
    if g.user.role == "citizen":
        own = {s.id for s in hazard.scans if s.user_id == g.user.id}
        result.scans = [s for s in result.scans if s.id in own]
    return result.model_dump(mode="json")


@bp.get("/hazards")
@login_required
def list_hazards():
    query = select(Hazard).order_by(Hazard.priority.desc(), Hazard.created_at)
    if status := read_query(HazardFilter).status:
        query = query.where(Hazard.status == status)
    return jsonify([HazardOut.model_validate(h) for h in get_db().scalars(query.limit(1000))])


@bp.get("/hazards/report.csv")
@login_required
def download_report():
    """The work list for the repair teams, most urgent first."""
    road_office_only()
    file = io.StringIO()
    writer = csv.writer(file)
    writer.writerow(
        ["latitude", "longitude", "status", "priority", "score", "potholes", "growth_per_30_days"]
    )
    query = select(Hazard).where(Hazard.status != "repaired").order_by(Hazard.priority.desc())
    for h in get_db().scalars(query):
        writer.writerow(
            [h.latitude, h.longitude, h.status, h.priority, h.score, h.potholes, h.growth]
        )
    return Response(file.getvalue(), mimetype="text/csv")


@bp.get("/hazards/<uuid:hazard_id>")
@login_required
def read_hazard(hazard_id: uuid.UUID):
    return show(get_hazard(hazard_id))


@bp.put("/hazards/<uuid:hazard_id>/status")
@login_required
def change_status(hazard_id: uuid.UUID):
    road_office_only()
    hazard, status = get_hazard(hazard_id), read_body(StatusIn).status
    if hazard.status == "repaired":
        raise Conflict("This place is already repaired.")
    if hazard.status != status:
        hazard.status = status
        add_event(hazard, g.user, "Repair planned" if status == "planned" else "Opened again")
        add_audit_log(get_db(), g.user, "hazard.status", str(hazard.id), status=status)
        get_db().commit()
    return show(hazard)


@bp.post("/hazards/<uuid:hazard_id>/repair")
@login_required
def check_repair(hazard_id: uuid.UUID):
    """The hazard is closed only if the network sees no damage on a new photo."""
    road_office_only()
    db, hazard = get_db(), get_hazard(hazard_id)
    if hazard.status == "repaired":
        raise Conflict("This place is already repaired.")
    scan = make_scan(
        read_file(), user_id=g.user.id, after_repair=True,
        latitude=hazard.latitude, longitude=hazard.longitude,
    )  # fmt: skip
    hazard.scans.append(scan)
    accepted = scan.score < DAMAGED
    if accepted:
        hazard.status = "repaired"
        add_event(hazard, g.user, "Repaired, photo checked")
        reporters = {s.user_id for s in hazard.scans if not s.after_repair}
        for user in db.scalars(select(User).where(User.id.in_(reporters))):
            notify(db, user, "Road repaired", "A place you reported is fixed.",
                   f"/app/hazards/{hazard.id}")  # fmt: skip
    else:
        add_event(hazard, g.user, f"Repair not accepted, damage score {scan.score}")
    add_audit_log(db, g.user, "hazard.repair_checked", str(hazard.id), accepted=accepted)
    db.commit()
    db.refresh(hazard)
    return {"accepted": accepted, "hazard": show(hazard)}
