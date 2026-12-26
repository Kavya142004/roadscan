"""Teaches the finished network one more question: is there a road in this photo at all?

    python -m ml.train_check

Without it the network finds a pothole in every photo of a face or a leaf, because it saw only roads.
The weights for lane, cracks and potholes stay as they are. The new answer uses what the encoder already
knows about the photo: 320 numbers about things (car, sky, edge of the road) and 576 about the texture. The
texture is important for a pothole from close up, where nothing else is visible. All numbers go into a logistic
regression.
"""

import json

import cv2
import keras
import numpy as np
import onnx
import pandas as pd
from keras import layers
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold, cross_val_predict
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from app.ml.road import HEIGHT, WIDTH
from ml.train_road import ARTIFACTS, fit_phone, read_india

ROADS = ("highway", "phone", "india")
REJECT = 0.96  # so many photos without a road have to be rejected


def summarize(network: keras.Model, photos: np.ndarray) -> np.ndarray:
    """In small parts, because all photos together need several GB of memory."""
    parts = np.array_split(np.arange(len(photos)), max(len(photos) // 16, 1))
    return np.vstack([network.predict_on_batch(photos[p].astype(np.float32)) for p in parts])


def zoom(photos: np.ndarray) -> np.ndarray:
    """The lower middle of each photo, larger: a road from close up."""
    height, width = photos.shape[1:3]
    parts = photos[:, height // 2 :, width // 4 : width * 3 // 4]
    return np.stack([cv2.resize(p, (WIDTH, HEIGHT), interpolation=cv2.INTER_LINEAR) for p in parts])


def some(rows: pd.DataFrame, split: str) -> np.ndarray:
    """At most about 600 photos, because neighbours look the same."""
    chosen = np.flatnonzero(rows["split"] == split)
    return chosen[:: max(len(chosen) // 600, 1)]


def main() -> None:
    network = keras.models.load_model("ml/road.keras", compile=False)
    # The decoder starts with an enlargement of the last output of the encoder, then it adds the one before
    things = next(x for x in network.layers if isinstance(x, layers.UpSampling2D)).input
    texture = next(x for x in network.layers if isinstance(x, layers.Concatenate)).input[1]
    summary = layers.Concatenate()([layers.GlobalAveragePooling2D()(x) for x in (things, texture)])
    features = keras.Model(network.input, summary)

    # Training parts with a group for each photo: copies of a photo have to stay together in the test below
    training, groups, tests = [], [], {}
    for name in ("highway", "phone"):
        photos = np.load(f"ml/{name}_photos.npy", mmap_mode="r")
        rows = pd.read_csv(f"ml/{name}.csv")
        chosen = some(rows, "training")
        few = chosen[::3]
        fit = fit_phone if name == "phone" else np.asarray
        training += [
            summarize(features, fit(photos[chosen])),
            summarize(features, zoom(photos[few])),
        ]
        groups += [rows["photo"].iloc[chosen], rows["photo"].iloc[few]]
        tests[name] = summarize(features, fit(photos[some(rows, "test")]))
    rows = pd.read_csv("ml/india.csv")
    for split in ("training", "test"):
        chosen = rows.iloc[some(rows, split)]
        photos = np.stack([read_india(r.photo, r.boxes)[0] for r in chosen.itertuples()])
        if split == "test":
            tests["india"] = summarize(features, photos)
        else:
            training.append(summarize(features, photos))
            groups.append(chosen["photo"])
    found = summarize(features, np.load("ml/other_photos.npy", mmap_mode="r"))
    tests["other"] = found[:300]
    others = len(found) - 300

    x = np.vstack([*training, found[300:]])
    y = np.repeat([1, 0], [len(x) - others, others])
    groups = np.concatenate([*groups, [f"other {i}" for i in range(others)]])
    model = make_pipeline(
        StandardScaler(), LogisticRegression(alpha=10, class_weight="balanced", max_iter=2000)
    )
    # Every photo gets an answer from a model that did not learn with it. This decides the limit.
    checked = cross_val_predict(
        model, x, y, groups=groups, cv=GroupKFold(5), method="predict_proba"
    )[:, 1]
    limit = round(float(np.quantile(checked[y == 0], REJECT)), 2)
    model.fit(x, y)

    chance = {name: model.predict_proba(part)[:, 1] for name, part in tests.items()}
    roads = np.concatenate([chance[name] for name in ROADS])
    truth = np.repeat([1, 0], [len(roads), 300])
    result = {
        "roads": len(roads),
        "roads_accepted": round(float((roads >= limit).mean()), 4),
        "phone_accepted": round(float((chance["phone"] >= limit).mean()), 4),
        "india_accepted": round(float((chance["india"] >= limit).mean()), 4),
        "others": len(chance["other"]),
        "others_rejected": round(float((chance["other"] < limit).mean()), 4),
        "auc": round(float(roc_auc_score(truth, np.append(roads, chance["other"]))), 4),
    }
    print("limit", limit, "roads accepted in training", (checked[y == 1] >= limit).mean().round(3))
    print(result)

    # The regression becomes the last layer of the network: a sum with weights and a sigmoid
    scaler, regression = model[0], model[1]
    weights = regression.coef_[0] / scaler.scale_
    start = regression.intercept_[0] - (weights * scaler.mean_).sum()
    answer = layers.Dense(1, activation="sigmoid", name="is_road")
    both = keras.Model(network.input, [network.output, answer(summary)])
    answer.set_weights([weights[:, None].astype(np.float32), np.array([start], np.float32)])
    both.predict(np.zeros((1, HEIGHT, WIDTH, 3)), verbose=0)
    path = str(ARTIFACTS / "road.onnx")
    both.export(path, format="onnx", verbose=False)
    file = onnx.load(path)
    del file.graph.input[1:]
    onnx.save(file, path)

    card = json.loads((ARTIFACTS / "model_card.json").read_text())
    card["check"] = {"limit": limit, "training": len(x)} | result
    (ARTIFACTS / "model_card.json").write_text(json.dumps(card, indent=1))


if __name__ == "__main__":
    main()
