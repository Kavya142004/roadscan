"""Downloads random photos without a road, so the network can learn what is not a road.

    python -m ml.prepare_others <folder with the csv files of Open Images>

Open Images V7, validation part (Google, labels CC BY 4.0, photos CC BY 2.0 by many people). The files
are ids.csv (validation-images-with-rotation.csv), validation-annotations-human-imagelabels.csv,
validation-annotations-machine-imagelabels.csv and oidv6-class-descriptions.csv.
"""

import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np
import pandas as pd

from app.ml.road import HEIGHT, WIDTH, cut

ADDRESS = "https://open-images-dataset.s3.amazonaws.com/validation/{}.jpg"
ROAD_WORDS = "road|street|asphalt|highway|lane|freeway|tarmac|intersection|driveway|parking|crossing|path|traffic"
COUNT = 1200


def load(name: str) -> np.ndarray | None:
    try:
        with urllib.request.urlopen(ADDRESS.format(name), timeout=20) as answer:
            photo = cv2.imdecode(np.frombuffer(answer.read(), np.uint8), cv2.IMREAD_COLOR)
        small = cv2.resize(cut(photo), (WIDTH, HEIGHT), interpolation=cv2.INTER_AREA)
        return cv2.cvtColor(small, cv2.COLOR_BGR2RGB)
    except (OSError, cv2.error):
        return None


def main() -> None:
    folder = Path(sys.argv[1])
    names = pd.read_csv(folder / "oidv6-class-descriptions.csv")
    road = names[names["DisplayName"].str.lower().str.contains(ROAD_WORDS, na=False)]["LabelName"]
    labels = pd.concat(
        pd.read_csv(folder / f"validation-annotations-{kind}-imagelabels.csv")
        for kind in ("human", "machine")
    )
    with_road = labels[labels["LabelName"].isin(road) & (labels["Confidence"] > 0.3)]["ImageID"]
    photos = pd.read_csv(folder / "ids.csv")["ImageID"]
    chosen = photos[~photos.isin(with_road)].sample(COUNT, random_state=4)
    with ThreadPoolExecutor(12) as pool:
        loaded = [photo for photo in pool.map(load, chosen) if photo is not None]
    np.save("ml/other_photos.npy", np.stack(loaded))
    print(len(loaded), "photos")


if __name__ == "__main__":
    main()
