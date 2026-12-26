"""Makes the demo photos, the pictures of the start page and of the model page.

    python -m ml.prepare_examples <highway folder "Dataset">

All photos are from the test highways, so the network never saw them. The places are examples on
real streets of Nagpur, India: the photos were not taken there. The demo shows potholes only where
the network is right. The model page shows random photos, also with mistakes.
"""

import json
import sys
from pathlib import Path

import cv2
import numpy as np
import pandas as pd

from app.ml.road import HEIGHT, POTHOLE, WIDTH, RoadResult, check_road, cut, draw

PUBLIC = Path("../frontend/public")
DATA = Path("app/data")
NUMBER_PLATE = "1083021_DF_080_080BDF0070_03280"  # a car can be recognized in this photo


def read(folder: Path, name: str) -> np.ndarray:
    return cv2.imread(str(folder / name / f"{name}_RAW.jpg"))


def compress(photo: np.ndarray, width: int = 900) -> np.ndarray:
    """A small JPEG file, as bytes."""
    height = round(photo.shape[0] * width / photo.shape[1])
    small = cv2.resize(photo, (width, height), interpolation=cv2.INTER_AREA)
    return cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 82])[1]


def save(path: Path, photo: np.ndarray, width: int = 900) -> None:
    path.write_bytes(compress(photo, width).tobytes())


def check_saved(photo: np.ndarray) -> RoadResult | None:
    """The answer for the small file, because the app never sees the large original."""
    return check_road(cut(cv2.imdecode(compress(photo), cv2.IMREAD_COLOR)))


def read_labels(folder: Path, name: str) -> np.ndarray:
    """What people have drawn, in the order of the network."""
    kinds = ("LANE", "CRACK", "POTHOLE")
    parts = [cv2.imread(str(folder / name / f"{name}_{kind}.png"), 0) for kind in kinds]
    return cut(np.stack(parts, -1)) > 127


def is_right(result: RoadResult, labels: np.ndarray) -> bool:
    """At least 30% of the drawn pothole is found, and at least 30% of the marks are right."""
    truth = cv2.resize(labels[..., POTHOLE].astype(np.uint8), (WIDTH, HEIGHT)) == 1
    marks = result.masks[..., POTHOLE]
    both = (truth & marks).sum()
    return both > 0.3 * truth.sum() and both > 0.3 * marks.sum()


def choose_places(random: np.random.Generator, count: int) -> list[tuple[float, float]]:
    """Points on large streets, at least 150 metres away from each other."""
    streets = json.loads((PUBLIC / "streets.json").read_text())["features"]
    large = [line for s in streets if s["properties"]["size"] >= 2
             for line in s["geometry"]["coordinates"]]  # fmt: skip
    places = []
    while len(places) < count:
        line = large[random.integers(len(large))]
        lon, lat = line[random.integers(len(line))][:2]
        inside = 21.126 < lat < 21.152 and 79.062 < lon < 79.098
        if inside and all(abs(lat - a) + abs(lon - b) > 0.0025 for a, b in places):
            places.append((round(lat, 6), round(lon, 6)))
    return places


def main() -> None:
    folder = Path(sys.argv[1])
    random = np.random.default_rng(12)
    rows = pd.read_csv("ml/highway.csv").query("split == 'test' and photo != @NUMBER_PLATE")
    rows = rows.sample(frac=1, random_state=3)
    found = {name: check_saved(read(folder, name)) for name in rows["photo"]}
    rows = rows[[found[n] is not None for n in rows["photo"]]].copy()
    rows["score"] = [found[n].score for n in rows["photo"]]
    rows["potholes"] = [found[n].potholes for n in rows["photo"]]

    # Model page: the first three photos in random order with a drawn pothole, good or bad result
    for i, name in enumerate(rows[rows["has_pothole"]]["photo"].head(3), 1):
        photo = cut(read(folder, name))
        save(PUBLIC / f"test-{i}-truth.jpg", draw(photo, read_labels(folder, name)), 640)
        save(PUBLIC / f"test-{i}-answer.jpg", draw(photo, found[name].masks), 640)

    alarms = rows[rows["has_pothole"] & (rows["potholes"] > 0)].sort_values("score")
    holes = alarms[[is_right(found[n], read_labels(folder, n)) for n in alarms["photo"]]]
    name = holes["photo"].iloc[-1]
    photo = cut(read(folder, name))
    save(PUBLIC / "landing-photo.jpg", photo, 1024)
    save(PUBLIC / "landing-result.jpg", draw(photo, found[name].masks), 1024)
    save(PUBLIC / "example.jpg", read(folder, holes["photo"].iloc[-4]))

    cracks = rows[(rows["potholes"] == 0) & (rows["score"] >= 8)].sort_values("score")
    good = rows[rows["score"] < 5]
    save(PUBLIC.parent / "e2e" / "repaired.jpg", read(folder, good["photo"].iloc[0]))
    print(len(cracks), "with cracks,", len(holes), "with a right pothole,", len(good), "good")
    used = {good["photo"].iloc[0]}

    def take(part: pd.DataFrame, position: float) -> str:
        """An unused photo. 0 is the smallest score of the part, 1 the largest."""
        free = part[~part["photo"].isin(used)]
        name = free["photo"].iloc[round(position * (len(free) - 1))]
        used.add(name)
        return name

    demo = []
    for position in (0.98, 0.9, 0.8, 0.7, 0.55, 0.4, 0.2):  # potholes
        demo.append({"photos": [[take(holes, position), int(random.integers(1, 20))]]})
    for start, end in ((0.05, 0.9), (0.1, 0.75), (0.2, 0.97), (0.0, 0.5), (0.3, 0.85)):
        first, last = take(cracks, start), take(cracks, end)  # growing cracks
        demo.append({"photos": [[first, int(random.integers(45, 75))], [last, 2]]})
    demo.append(  # first cracks, then a pothole
        {"photos": [[take(cracks, 0.2), 80], [take(cracks, 0.7), 41], [take(holes, 0.85), 3]]}
    )
    for position in (0.1, 0.3, 0.5, 0.6):  # one photo of cracks
        demo.append({"photos": [[take(cracks, position), int(random.integers(3, 30))]]})
    for position in (0.75, 0.6):
        demo.append({"photos": [[take(holes, position), 25]], "status": "planned"})
    for position in (0.5, 0.65, 0.3):
        demo.append({"photos": [[take(holes, position), 60]], "status": "repaired",
                     "repair": [take(good, float(random.random())), 12]})  # fmt: skip
    places = choose_places(random, len(demo))
    demo = [{"latitude": a, "longitude": b} | d for (a, b), d in zip(places, demo, strict=True)]

    (DATA / "photos").mkdir(parents=True, exist_ok=True)
    names = [name for d in demo for name, _ in [*d["photos"], d.get("repair", [None, 0])] if name]
    for name in names:
        save(DATA / "photos" / f"{name}.jpg", read(folder, name))
    (DATA / "demo.json").write_text(json.dumps(demo, indent=1))
    print(len(demo), "places,", len(names), "photos")


if __name__ == "__main__":
    main()
