"""Makes arrays with all photos and with the drawn lane, cracks and potholes.

    python -m ml.prepare_photos <highway folder "Dataset"> <phone folder with "train" and "valid"> <folder "India">

Highways: github.com/biankatpas/Cracks-and-Potholes-in-Road-Images-Dataset (MIT), photos of the
Brazilian road authority DNIT. The name of a photo contains the state and the number of the highway.
Phones: universe.roboflow.com/farzad/pothole_segmentation_yolov8 (CC BY 4.0). Only potholes are
drawn there. Three changed copies of each training photo belong together.
India: RDD2020 (doi:10.17632/5ty2wb6gvg.1, CC BY 4.0), photos of a phone behind the windscreen of a car. Damage is
marked with boxes and not drawn, see `draw_boxes` in train_road.py.
"""

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from xml.etree import ElementTree

import cv2
import numpy as np
import pandas as pd

from app.ml.road import HEIGHT, WIDTH

KINDS = ("LANE", "CRACK", "POTHOLE")
# Complete highways, so test and training never show the same road
SPLITS = {
    "DF_080": "test", "ES_259": "test", "DF_010": "test",
    "DF_020": "validation", "DF_070": "validation", "DF_060": "validation",
}  # fmt: skip


PHONE_SIZE = 672
BOXES = {
    "D40": "pothole",
    "D00": "crack",
    "D01": "crack",
    "D10": "crack",
    "D11": "crack",
    "D20": "crack",
}


def read_highway(folder: Path) -> tuple[np.ndarray, np.ndarray]:
    photo = cv2.imread(str(folder / f"{folder.name}_RAW.jpg"))
    masks = [cv2.imread(str(folder / f"{folder.name}_{k}.png"), 0) for k in KINDS]
    small = cv2.resize(photo, (WIDTH, HEIGHT), interpolation=cv2.INTER_AREA)
    # Cracks are thinner than one small pixel. A quarter of the pixel is enough to keep them.
    shares = [cv2.resize(m, (WIDTH, HEIGHT), interpolation=cv2.INTER_AREA) for m in masks]
    return cv2.cvtColor(small, cv2.COLOR_BGR2RGB), np.stack(shares, axis=-1) >= 64


def read_phone(path: Path) -> tuple[np.ndarray, np.ndarray]:
    """The label file has one line per pothole: class and the corners from 0 to 1."""
    photo = cv2.resize(
        cv2.imread(str(path)), (PHONE_SIZE, PHONE_SIZE), interpolation=cv2.INTER_AREA
    )
    mask = np.zeros((PHONE_SIZE, PHONE_SIZE), np.uint8)
    for line in (path.parents[1] / "labels" / f"{path.stem}.txt").read_text().splitlines():
        corners = np.array(line.split()[1:], float).reshape(-1, 2) * PHONE_SIZE
        cv2.fillPoly(mask, [corners.astype(np.int32)], 1)
    return cv2.cvtColor(photo, cv2.COLOR_BGR2RGB), mask[..., None] == 1


def read_boxes(path: Path) -> list[dict]:
    """The damages of one photo. Other marks, for example faded lines, are not a danger."""
    result = []
    for mark in ElementTree.parse(path).iter("object"):
        kind = BOXES.get(mark.findtext("name"))
        if kind:
            box = [
                int(float(mark.findtext(f"bndbox/{k}"))) for k in ("xmin", "ymin", "xmax", "ymax")
            ]
            result.append({"kind": kind, "box": box})
    return result


def list_india(folder: Path) -> pd.DataFrame:
    """The photos stay files. The numbers follow the drives, so the last part shows other streets than the first."""
    files = sorted((folder / "annotations" / "xmls").glob("*.xml"))
    marks = [read_boxes(file) for file in files]
    rows = pd.DataFrame({"photo": [folder / "images" / f"{file.stem}.jpg" for file in files]})
    place = np.arange(len(rows)) / len(rows)
    rows["split"] = np.select([place >= 0.88, place >= 0.8], ["test", "validation"], "training")
    rows["has_pothole"] = [any(m["kind"] == "pothole" for m in found) for found in marks]
    rows["has_crack"] = [any(m["kind"] == "crack" for m in found) for found in marks]
    rows["boxes"] = [json.dumps(found) for found in marks]
    return rows


def save(name: str, rows: pd.DataFrame, results: list) -> None:
    np.save(f"ml/{name}_photos.npy", np.stack([photo for photo, _ in results]))
    np.save(f"ml/{name}_masks.npy", np.stack([mask for _, mask in results]))
    rows["has_pothole"] = [bool(mask[..., -1].any()) for _, mask in results]
    rows.to_csv(f"ml/{name}.csv", index=False)


def main() -> None:
    folders = sorted(p for p in Path(sys.argv[1]).iterdir() if p.is_dir())
    rows = pd.DataFrame({"photo": [p.name for p in folders]})
    rows["highway"] = ["_".join(p.name.split("_")[1:3]) for p in folders]
    rows["split"] = rows["highway"].map(SPLITS).fillna("training")
    with ThreadPoolExecutor() as pool:
        save("highway", rows, list(pool.map(read_highway, folders)))
    print(rows.groupby(["split", "highway"])["has_pothole"].agg(["size", "sum"]))

    files = sorted(Path(sys.argv[2]).glob("*/images/*.jpg"))
    rows = pd.DataFrame({"photo": [p.stem.split(".rf.")[0] for p in files]})
    rows["split"] = ["test" if p.parts[-3] == "valid" else "training" for p in files]
    names = np.sort(rows[rows["split"] == "training"]["photo"].unique())
    chosen = np.random.default_rng(8).choice(names, 30, replace=False)
    rows.loc[rows["photo"].isin(chosen), "split"] = "validation"
    # One copy of a photo is enough to validate
    keep = ~((rows["split"] == "validation") & rows.duplicated("photo"))
    with ThreadPoolExecutor() as pool:
        results = list(pool.map(read_phone, [f for f, k in zip(files, keep, strict=True) if k]))
    rows = rows[keep].reset_index(drop=True)
    save("phone", rows, results)
    print(rows["split"].value_counts())

    rows = list_india(Path(sys.argv[3]).resolve())
    rows.to_csv("ml/india.csv", index=False)
    print(rows.groupby("split")[["has_pothole", "has_crack"]].agg(["size", "sum"]))


if __name__ == "__main__":
    main()
