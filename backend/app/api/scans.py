import uuid
from datetime import UTC, datetime, timedelta

from flask import Blueprint, Response, g, jsonify, request
from pydantic import AwareDatetime, BaseModel, computed_field, field_validator, model_validator
from pydantic import Field as Limits
from sqlalchemy import func, select

from app.api.deps import login_required, paginate
from app.api.schemas import ApiModel
from app.core.cache import check_rate_limit
from app.core.errors import AppError, NotFound
from app.db.models import Hazard, Scan
from app.db.session import get_db
from app.ml.road import check_road, cut, draw, load_model_card
from app.services.hazards import connect, level, update_hazard
from app.services.photos import PhotoError, read_photo, to_jpeg
from app.services.places import read_place

bp = Blueprint("scans", __name__)
OLDEST = timedelta(days=30)


class ScanOut(ApiModel):
    id: uuid.UUID
    hazard_id: uuid.UUID | None
    after_repair: bool
    latitude: float | None
    longitude: float | None
    pothole_share: float
    crack_share: float
    potholes: int
    score: int
    created_at: datetime

    @computed_field
    @property
    def level(self) -> str:
        return level(self.score)


class ScanIn(BaseModel):
    latitude: float | None = Limits(default=None, ge=-90, le=90)
    longitude: float | None = Limits(default=None, ge=-180, le=180)
    taken_at: AwareDatetime | None = None  # photos of the drive mode can arrive days later

    @field_validator("taken_at")
    @classmethod
    def recent(cls, value: datetime | None):
        age = datetime.now(UTC) - value if value else timedelta(0)
        if not -timedelta(minutes=5) <= age <= OLDEST:
            raise ValueError("The photo must be from the last 30 days.")
        return value

    @model_validator(mode="after")
    def both_or_none(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Send latitude and longitude together.")
        return self


def make_scan(data: bytes, **values) -> Scan:
    """Opens the photo and asks the network. Also used for repairs and for the demo data."""
    try:
        photo = cut(read_photo(data))
    except PhotoError as error:
        raise AppError(str(error)) from error
    result = check_road(photo)
    if result is None:
        raise AppError("There is no road in this photo. Point the camera at the road.")
    values.setdefault("created_at", datetime.now(UTC))
    return Scan(
        pothole_share=round(result.pothole_share, 4), crack_share=round(result.crack_share, 4),
        potholes=result.potholes, score=result.score,
        photo=to_jpeg(photo), overlay=to_jpeg(draw(photo, result.masks)), **values,
    )  # fmt: skip


def read_file() -> bytes:
    file = request.files.get("file")
    if file is None:
        raise AppError("Choose a photo.")
    return file.read()


@bp.post("/scans")
@login_required
def create_scan():
    """The place comes from the form or from the photo. Without a place there is only a result."""
    check_rate_limit(f"scan:{g.user.id}", 300, 3600)  # a long drive finds many places
    data, db = read_file(), get_db()
    form = ScanIn.model_validate({k: v for k, v in request.form.items() if v})
    place = (form.latitude, form.longitude)
    if form.latitude is None:
        place = read_place(data) or (None, None)
    taken = form.taken_at or datetime.now(UTC)
    scan = make_scan(
        data, user_id=g.user.id, latitude=place[0], longitude=place[1], created_at=taken
    )
    connect(db, scan, g.user)
    db.add(scan)
    db.commit()
    return jsonify(ScanOut.model_validate(scan)), 201


@bp.get("/scans")
@login_required
def list_scans():
    query = select(Scan).where(Scan.user_id == g.user.id)
    return paginate(query.order_by(Scan.created_at.desc()), ScanOut)


def get_scan(scan_id: uuid.UUID) -> Scan:
    """Photos can show people or cars, so only the owner and the road office see them."""
    scan = get_db().get(Scan, scan_id)
    if scan is None or (scan.user_id != g.user.id and g.user.role == "citizen"):
        raise NotFound("Photo not found.")
    return scan


@bp.get("/scans/<uuid:scan_id>")
@login_required
def read_scan(scan_id: uuid.UUID):
    return jsonify(ScanOut.model_validate(get_scan(scan_id)))


@bp.get("/scans/<uuid:scan_id>/<any(photo, overlay):kind>")
@login_required
def read_picture(scan_id: uuid.UUID, kind: str):
    picture = getattr(get_scan(scan_id), kind)
    return Response(
        picture, mimetype="image/jpeg", headers={"Cache-Control": "private, max-age=3600"}
    )


@bp.delete("/scans/<uuid:scan_id>")
@login_required
def delete_scan(scan_id: uuid.UUID):
    db, scan = get_db(), get_scan(scan_id)
    if scan.user_id != g.user.id:
        raise NotFound("Photo not found.")
    hazard = scan.hazard
    db.delete(scan)
    db.flush()
    if hazard is not None:
        db.refresh(hazard)
        if hazard.scans:
            update_hazard(hazard)
        else:
            db.delete(hazard)
    db.commit()
    return "", 204


@bp.get("/dashboard")
@login_required
def dashboard():
    db = get_db()
    states = dict(db.execute(select(Hazard.status, func.count()).group_by(Hazard.status)).all())
    mine = db.scalar(select(func.count()).where(Scan.user_id == g.user.id))
    open_ones = Hazard.status == "open"
    return {
        "states": states,
        "urgent": db.scalar(select(func.count()).where(open_ones, Hazard.priority >= 50)),
        "early_warnings": db.scalar(
            select(func.count()).where(open_ones, Hazard.potholes == 0, Hazard.growth >= 1)
        ),
        "my_photos": mine,
    }


@bp.get("/model-card")
@login_required
def read_model_card():
    return load_model_card()
