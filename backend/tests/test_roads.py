"""Rules for damaged places. The network is replaced by fixed answers where the rules matter."""

import io
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import cv2
import numpy as np
import pytest
from PIL import Image

from app.api import scans as scans_api
from app.db.models import Hazard, Scan
from app.ml.road import (
    HEIGHT,
    ROAD,
    WIDTH,
    RoadResult,
    check_road,
    cut,
    keep_large,
    load_model_card,
    rate,
)
from app.services import hazards
from app.services.places import read_place

HERE = {"latitude": 21.14, "longitude": 79.08}


def make_photo(gps: tuple | None = None) -> io.BytesIO:
    image = Image.fromarray(np.random.default_rng(1).integers(0, 255, (320, 512, 3), np.uint8))
    exif = Image.Exif()
    if gps:
        exif[0x8825] = {1: gps[0], 2: gps[1], 3: gps[2], 4: gps[3]}
    file = io.BytesIO()
    image.save(file, "JPEG", exif=exif)
    file.seek(0)
    return file


@pytest.fixture
def road(monkeypatch):
    """road(potholes, pothole_share, crack_share) sets what the network says next."""

    def set_answer(potholes: int, pothole_share: float, crack_share: float) -> None:
        masks = np.zeros((HEIGHT, WIDTH, 3), bool)
        score = rate(pothole_share, crack_share)
        result = RoadResult(pothole_share, crack_share, potholes, score, masks)
        monkeypatch.setattr(scans_api, "check_road", lambda photo: result)

    set_answer(1, 0.04, 0.02)
    return set_answer


def upload(account, place: dict | None = None, photo: io.BytesIO | None = None):
    form = {"file": (photo or make_photo(), "road.jpg")} | (place or {})
    return account.post("/scans", data=form)


@pytest.fixture
def engineer(make_account):
    return make_account("engineer@example.com", "engineer")


CASES = json.loads((Path(__file__).parent / "road_cases.json").read_text())


def test_score_rules():
    """The browser has the same rules, and its test reads the same file."""
    for case in CASES["rate"]:
        assert rate(case["potholes"], case["cracks"]) == case["score"]
    assert [hazards.level(s) for s in (0, 8, 25, 50)] == ["good", "low", "medium", "high"]


@pytest.mark.parametrize("case", CASES["cut"])
def test_cut_keeps_the_lower_part(case):
    rows, columns = np.indices((case["height"], case["width"]), np.int32)
    part = cut(np.stack([columns, rows], axis=2))
    left, top, width, height = case["part"]
    assert part[0, 0].tolist() == [left, top] and part.shape == (height, width, 2)


@pytest.mark.parametrize("case", CASES["spots"])
def test_small_spots_are_no_potholes(case):
    mask = np.zeros((40, 60), bool)
    for left, top, width, height in case["boxes"]:
        mask[top : top + height, left : left + width] = True
    large, count = keep_large(mask)
    assert (count, large.sum()) == (case["count"], case["pixels"])


def test_photos_of_a_drive_keep_their_time(user, road):
    then = datetime.now(UTC) - timedelta(days=3)
    answer = upload(user, HERE | {"taken_at": then.isoformat()})
    assert answer.json["created_at"][:16] == then.isoformat()[:16]
    for days in (40, -1):
        wrong = datetime.now(UTC) - timedelta(days=days)
        assert upload(user, HERE | {"taken_at": wrong.isoformat()}).status_code == 422


def test_photo_starts_a_hazard(user, road):
    answer = upload(user, HERE)
    assert answer.status_code == 201
    scan = answer.json
    assert scan["level"] == "high" and scan["hazard_id"]
    [hazard] = user.get("/hazards").json
    assert hazard["id"] == scan["hazard_id"] and hazard["score"] == scan["score"]
    assert user.get("/dashboard").json["states"] == {"open": 1}


def test_good_road_or_no_place_is_not_reported(user, road):
    assert upload(user).json["hazard_id"] is None
    road(0, 0, 0.01)
    assert upload(user, HERE).json["hazard_id"] is None
    assert user.get("/hazards").json == []
    assert user.get("/scans").json["total"] == 2


def test_photos_of_the_same_place_belong_together(user, admin, road):
    first = upload(user, HERE).json
    near = {"latitude": 21.1401, "longitude": 79.08}  # 11 metres
    far = {"latitude": 21.1405, "longitude": 79.08}  # 56 metres
    assert upload(admin, near).json["hazard_id"] == first["hazard_id"]
    assert upload(admin, far).json["hazard_id"] != first["hazard_id"]
    detail = user.get(f"/hazards/{first['hazard_id']}").json
    assert detail["priority"] == round(0.7 * first["score"] + 2)  # two people reported it


def test_place_from_the_photo(user, road):
    gps = ("N", (21.0, 8.0, 24.0), "E", (79.0, 4.0, 48.0))
    scan = upload(user, photo=make_photo(gps)).json
    assert (scan["latitude"], scan["longitude"]) == pytest.approx((21.14, 79.08))
    south = make_photo(("S", (10.0, 30.0, 0.0), "W", (48.0, 0.0, 0.0)))
    assert read_place(south.getvalue()) == pytest.approx((-10.5, -48))
    assert read_place(make_photo().getvalue()) is None
    assert read_place(b"no photo") is None


@pytest.mark.parametrize("place", [{"latitude": 95, "longitude": 1}, {"latitude": 21}])
def test_wrong_place(user, road, place):
    assert upload(user, place).status_code == 422


def test_growth_and_forecast(user, road, db):
    road(0, 0, 0.04)
    hazard_id = upload(user, HERE).json["hazard_id"]
    old = db.query(Scan).one()
    old.created_at = datetime.now(UTC) - timedelta(days=30)
    db.commit()
    road(0, 0, 0.12)
    upload(user, HERE)
    hazard = user.get(f"/hazards/{hazard_id}").json
    assert hazard["growth"] == pytest.approx(20, abs=0.2)  # from 10 to 30 points
    assert hazard["days_until_dangerous"] == 30
    assert user.get("/dashboard").json["early_warnings"] == 1


def test_forecast_rules():
    assert hazards.days_until_dangerous(50, 10) is None  # already dangerous
    assert hazards.days_until_dangerous(20, 0.5) is None  # does not grow
    assert hazards.days_until_dangerous(40, 5) == 60


def test_repair_needs_a_clean_photo(user, engineer, road):
    hazard_id = upload(user, HERE).json["hazard_id"]
    page = f"/hazards/{hazard_id}"
    assert engineer.put(f"{page}/status", json={"status": "planned"}).json["status"] == "planned"

    refused = engineer.post(f"{page}/repair", data={"file": (make_photo(), "a.jpg")}).json
    assert refused["accepted"] is False and refused["hazard"]["status"] == "planned"
    road(0, 0, 0.005)
    accepted = engineer.post(f"{page}/repair", data={"file": (make_photo(), "a.jpg")}).json
    assert accepted["accepted"] is True and accepted["hazard"]["status"] == "repaired"
    assert engineer.put(f"{page}/status", json={"status": "open"}).status_code == 409
    [message] = user.get("/notifications").json["items"]
    assert message["title"] == "Road repaired"

    road(1, 0.04, 0)  # new damage at the same place is a new hazard
    assert upload(user, HERE).json["hazard_id"] != hazard_id


def test_roles_and_private_photos(user, engineer, make_account, road):
    scan = upload(user, HERE).json
    other = make_account("other@example.com")
    for path in ("", "/photo", "/overlay"):
        assert user.get(f"/scans/{scan['id']}{path}").status_code == 200
        assert engineer.get(f"/scans/{scan['id']}{path}").status_code == 200
        assert other.get(f"/scans/{scan['id']}{path}").status_code == 404
    page = f"/hazards/{scan['hazard_id']}"
    assert len(user.get(page).json["scans"]) == 1 and other.get(page).json["scans"] == []
    assert other.put(f"{page}/status", json={"status": "planned"}).status_code == 403
    assert other.post(f"{page}/repair").status_code == 403
    assert other.get("/hazards/report.csv").status_code == 403
    assert engineer.request("DELETE", f"/scans/{scan['id']}").status_code == 404
    lines = engineer.get("/hazards/report.csv").text.splitlines()
    assert len(lines) == 2 and lines[0].startswith("latitude,longitude,status,priority")


def test_delete_photo(user, admin, road, db):
    first = upload(user, HERE).json
    second = upload(admin, HERE).json
    assert user.request("DELETE", f"/scans/{first['id']}").status_code == 204
    assert len(admin.get(f"/hazards/{first['hazard_id']}").json["scans"]) == 1
    assert admin.request("DELETE", f"/scans/{second['id']}").status_code == 204
    assert db.query(Hazard).count() == 0


def test_bad_files(user):
    answer = user.post("/scans", data={"file": (io.BytesIO(b"text"), "a.jpg")})
    assert answer.status_code == 400
    assert user.post("/scans", data={}).status_code == 400


def test_sign_in_needed(client):
    for path in ("/scans", "/hazards", "/dashboard", "/model-card"):
        assert client.get(f"/api/v1{path}").status_code == 401


def test_real_network():
    """The trained network, not a replacement: it measures more cracks on the worse road."""
    card = load_model_card()
    assert card["test"]["crack_share_correlation"] > 0.7
    demo = json.loads(Path("app/data/demo.json").read_text())
    first, last = (
        check_road(cut(cv2.imread(f"app/data/photos/{name}.jpg"))) for name, _ in demo[7]["photos"]
    )
    assert first.crack_share < last.crack_share
    assert last.potholes == 0 and last.masks[..., ROAD].mean() > 0.3
    assert card["check"]["others_rejected"] > 0.9
    assert check_road(np.full((640, 1024, 3), 120, np.uint8)) is None
