"""Trains a U-Net that finds the lane, cracks and potholes.

    python -m ml.train_road             from the ImageNet weights
    python -m ml.train_road continue 0  from the last network in ml/road.keras, for example after new photos were added
    python -m ml.train_road continue 3  after a crash: goes on after 3 finished epochs
    python -m ml.train_road evaluate    only measures the finished network

The encoder is MobileNetV2 with ImageNet weights. The decoder makes the picture large again and
gets the features of every size from the encoder. That is why thin cracks are not lost.

The network learns from three sources. Highway photos have all three labels. Phone photos have only
potholes, so their unknown labels do not count in the loss. Photos from India have boxes instead of drawings,
`draw_boxes` explains how the network can learn from them.
"""

import json
import sys
from datetime import date
from pathlib import Path

import cv2
import keras
import numpy as np
import onnx
import pandas as pd
import tensorflow as tf
from keras import layers

from app.ml.road import (
    CRACK,
    HEIGHT,
    POTHOLE,
    ROAD,
    WIDTH,
    ask_network,
    cut,
    keep_large,
    load_road_model,
)

ARTIFACTS = Path("app/ml/artifacts")
CROP = (288, 352)
BATCH, STEPS = 12, 250
EDGE = 8  # pixels
HIGHWAY, PHONE, INDIA = range(3)  # the sources
TURNS = (HIGHWAY, INDIA, PHONE, INDIA)  # half of every batch is the hard part: busy streets
CHOICES = [round(0.2 + 0.05 * i, 2) for i in range(13)]  # possible limits
MIN_CRACK = 200  # pixels, fewer are not a crack
# Epochs, learning rate, all layers? First only the new layers learn, because their wrong answers at the
# beginning would destroy what the encoder already knows.
STAGES = ((3, 1e-3, False), (15, 2e-4, True))
SIZES = ("block_1_expand_relu", "block_3_expand_relu", "block_6_expand_relu",
         "block_13_expand_relu", "block_16_project_BN")  # 1/2, 1/4, 1/8, 1/16, 1/32  # fmt: skip


def build_model(height: int, width: int) -> keras.Model:
    base = keras.applications.MobileNetV2((height, width, 3), include_top=False)
    encoder = keras.Model(base.input, [base.get_layer(name).output for name in SIZES])
    photo = keras.Input((height, width, 3))
    *features, x = encoder(layers.Rescaling(1 / 127.5, -1)(photo), training=False)
    for filters, feature in zip((160, 96, 64, 48), reversed(features), strict=True):
        x = layers.UpSampling2D(interpolation="bilinear")(x)
        x = layers.Concatenate()([x, feature])
        for _ in range(2):
            x = layers.SeparableConv2D(filters, 3, padding="same", use_bias=False)(x)
            x = layers.ReLU()(layers.BatchNormalization()(x))
    x = layers.UpSampling2D(interpolation="bilinear")(x)
    x = layers.SeparableConv2D(24, 3, padding="same", activation="relu")(x)
    return keras.Model(photo, layers.Conv2D(3, 1, activation="sigmoid")(x))


def dice(truth, answer, photos):
    """1 minus the overlap for lane, crack and pothole. `photos` is 1 for the photos that count."""
    both = tf.reduce_sum(truth * answer * photos, (0, 1, 2))
    total = tf.reduce_sum((truth + answer) * photos, (0, 1, 2))
    return 1 - (2 * both + 1) / (total + 1)


def draw_boxes(boxes: list[dict]) -> np.ndarray:
    """Labels of a photo from India: lane, crack, pothole, then for each of them "is it known?", and the crack boxes.

    A pothole is about an ellipse in its box. Between ellipse and box nobody knows, so these pixels do not count.
    A crack is a thin line somewhere in its box. The pixels do not count there, but the loss wants some of them.
    Outside of all boxes the road has no damage. That is what the network needs most: it saw no busy streets before.
    """
    truth = np.zeros((HEIGHT, WIDTH, 7), np.float32)
    known, inside = np.ones((HEIGHT, WIDTH, 2), np.uint8), np.zeros((HEIGHT, WIDTH), np.uint8)
    pothole = np.zeros((HEIGHT, WIDTH), np.uint8)
    for mark in boxes:
        left, top, right, bottom = mark["box"]
        if bottom <= 0 or top >= HEIGHT:
            continue
        kind = 1 if mark["kind"] == "pothole" else 0
        known[max(top, 0) : bottom, max(left, 0) : right, kind] = 0
        if kind:
            middle = ((left + right) // 2, (top + bottom) // 2)
            axes = (int((right - left) * 0.35), int((bottom - top) * 0.35))
            cv2.ellipse(pothole, middle, axes, 0, 0, 360, 1, -1)
        else:
            inside[max(top, 0) : bottom, max(left, 0) : right] = 1
    truth[..., POTHOLE] = pothole
    truth[..., 3 + CRACK] = known[..., 0]
    truth[..., 3 + POTHOLE] = np.maximum(known[..., 1], pothole)
    truth[..., 6] = inside
    return truth


def read_india(path: str, boxes: str) -> tuple[np.ndarray, list[dict]]:
    """Cuts and scales the photo like the app does, and moves the boxes with it."""
    photo = cv2.imread(path)
    part = cut(photo)
    top, scale = (photo.shape[0] - part.shape[0]) * 2 // 3, WIDTH / part.shape[1]
    small = cv2.resize(part, (WIDTH, HEIGHT), interpolation=cv2.INTER_AREA)
    marks = json.loads(boxes)
    for mark in marks:
        left, upper, right, lower = mark["box"]
        mark["box"] = [round(v * scale) for v in (left, upper - top, right, lower - top)]
    return cv2.cvtColor(small, cv2.COLOR_BGR2RGB), marks


def loss(truth, answer):
    """Cross-entropy and Dice, only for the pixels with known labels.

    Potholes on phone photos are a hundred times larger than on highway photos. Together in one sum
    the small ones would not count, so each source has its own Dice loss.
    """
    truth, known, inside, source = truth[..., :3], truth[..., 3:6], truth[..., 6], truth[:, 0, 0, 7]
    answer = tf.clip_by_value(answer, 1e-6, 1 - 1e-6)
    entropy = -(truth * tf.math.log(answer) + (1 - truth) * tf.math.log(1 - answer)) * known

    def overlap(number):
        photos = tf.cast(source == number, tf.float32)[:, None, None, None]
        return dice(truth, answer, photos * known)

    overlaps = tf.reduce_sum(overlap(HIGHWAY) * [1.0, 1.0, 2.0])
    overlaps += overlap(PHONE)[POTHOLE] + overlap(INDIA)[POTHOLE]

    # In a box with a crack the 64 strongest pixels have to say "crack". The edge of the picture does not
    # count: a box that is cut there was a cheap place for the network to put them.
    size = CROP[0] * CROP[1]

    def strongest(pixels):
        return tf.reduce_mean(tf.math.top_k(tf.reshape(pixels, (-1, size)), 64).values, 1)

    inside *= tf.pad(
        tf.ones((CROP[0] - 2 * EDGE, CROP[1] - 2 * EDGE)), [[EDGE, EDGE], [EDGE, EDGE]]
    )
    has_box = tf.cast(tf.reduce_sum(inside, (1, 2)) > 400, tf.float32)
    lines = -tf.math.log(strongest(answer[..., CRACK] * inside) + 1e-6) * has_box
    boxes = tf.reduce_sum(lines) / (tf.reduce_sum(has_box) + 1)

    # The overlap adds up all photos, so a few large potholes hide the small ones far away. Here every photo
    # with a pothole counts the same: how much of it is found?
    area = tf.reduce_sum(truth[..., POTHOLE], (1, 2))
    has_hole = tf.cast(area > 60, tf.float32)
    share = tf.reduce_sum(answer[..., POTHOLE] * truth[..., POTHOLE], (1, 2)) / (area + 1)
    holes = -tf.math.log(share + 1e-6) * has_hole
    boxes += tf.reduce_sum(holes) / (tf.reduce_sum(has_hole) + 1)

    # Where a person marked nothing, the 64 strongest pixels have to say "no damage", because one wrong
    # spot is already a false alarm. In the mean of all pixels such a small spot would not count. The pixels
    # next to a drawn pothole do not count, because nobody draws the border exactly.
    near = tf.nn.max_pool2d(truth, 17, 1, "SAME")
    street, car = (tf.cast(part, tf.float32) for part in (source == INDIA, source != PHONE))
    alarms = 0.0
    for kind, photos in ((CRACK, street), (POTHOLE, car)):
        outside = known[..., kind] * (1 - near[..., kind])
        wrong = -tf.math.log(1 - strongest(answer[..., kind] * outside)) * photos
        alarms += tf.reduce_sum(wrong) / (tf.reduce_sum(photos) + 1)
    return tf.reduce_mean(entropy) + overlaps / 5 + (boxes + alarms) / 10


class Crops(keras.utils.PyDataset):
    """Random parts of random photos. Half of them show a pothole, otherwise it would be rare."""

    def __init__(self, highway: tuple, phone: tuple, india: pd.DataFrame):
        super().__init__(workers=2, max_queue_size=4)
        self.drawn, self.india = (highway, phone), india
        self.rows = [self.choose(rows) for rows in (highway[2], phone[2], india)]

    @staticmethod
    def choose(rows: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
        """The training rows with a pothole, and all of them."""
        chosen = rows["split"] == "training"
        return np.flatnonzero(chosen & rows["has_pothole"]), np.flatnonzero(chosen)

    def __len__(self):
        return STEPS

    def __getitem__(self, index):
        random = np.random.default_rng()
        crops = [self.crop(random, source=TURNS[i % len(TURNS)]) for i in range(BATCH)]
        photos, truths = (np.stack(part) for part in zip(*crops, strict=True))
        return photos, truths

    def read(self, source: int, row: int) -> tuple[np.ndarray, np.ndarray]:
        """The photo and its labels in the format of `draw_boxes`."""
        if source == INDIA:
            photo, boxes = read_india(*self.india.loc[row, ["photo", "boxes"]])
            return photo, draw_boxes(boxes)
        photos, masks, _ = self.drawn[source]
        truth = np.zeros((*photos.shape[1:3], 7), np.float32)
        if source == HIGHWAY:
            truth[..., :3], truth[..., 3:6] = masks[row], 1
        else:
            truth[..., POTHOLE], truth[..., 3 + POTHOLE] = masks[row][..., 0], 1
        return photos[row], truth

    def crop(self, random, source: int):
        with_pothole, everything = self.rows[source]
        photo, truth = self.read(
            source, random.choice(with_pothole if random.random() < 0.5 else everything)
        )
        size = np.array(photo.shape[:2])
        zoom = random.uniform(0.75, 1.6) if source == PHONE else random.uniform(0.7, 1.15)
        part = np.minimum((np.array(CROP) * zoom).astype(int), size)
        corner = random.integers(0, size - part + 1)
        spots = np.argwhere(truth[::8, ::8, POTHOLE])
        if len(spots) and random.random() < 0.6:  # a pothole near the middle
            middle = random.choice(spots) * 8
            corner = np.clip(middle - part // 2 + random.integers(-40, 41, 2), 0, size - part)
        window = (slice(corner[0], corner[0] + part[0]), slice(corner[1], corner[1] + part[1]))
        photo = cv2.resize(photo[window], CROP[::-1], interpolation=cv2.INTER_AREA).astype(
            np.float32
        )
        # OpenCV scales at most four channels at once
        labels = [
            cv2.resize(part, CROP[::-1], interpolation=cv2.INTER_AREA) > 0.3
            for part in (truth[window][..., :3], truth[window][..., 3:])
        ]
        truth = np.concatenate([*labels, np.full((*CROP, 1), source)], axis=-1).astype(np.float32)
        if random.random() < 0.5:
            photo, truth = photo[:, ::-1], truth[:, ::-1]
        photo = tf.image.adjust_contrast(photo, random.uniform(0.6, 1.5))
        photo = tf.image.adjust_saturation(photo / 255, random.uniform(0.3, 1.5)) * 255
        photo = photo + random.uniform(-35, 35)
        return np.clip(photo, 0, 255).astype(np.float32), truth.copy()


class WatchEncoder(keras.callbacks.Callback):
    """A learning rate that is too high can kill the deep layers: then every photo gives the same numbers,
    and only the loss, which gets a little better every time, does not show it."""

    def __init__(self, encoder: keras.Model, photos: np.ndarray):
        super().__init__()
        self.encoder, self.photos = encoder, photos.astype(np.float32) / 127.5 - 1

    def on_epoch_end(self, epoch, logs=None):
        numbers = self.encoder.predict_on_batch(self.photos)[-1].mean((1, 2))
        difference = float(numbers.std(0).mean())
        print(f"difference between photos in the deepest layer: {difference:.4f}")
        if difference < 0.001:
            raise RuntimeError("The deep layers of the encoder are dead.")


def train(
    model: keras.Model, data: keras.utils.PyDataset, photos: np.ndarray, stages: tuple, done: int
) -> None:
    encoder = next(layer for layer in model.layers if isinstance(layer, keras.Model))
    # A copy after every epoch, so a crash does not cost everything
    copy = keras.callbacks.ModelCheckpoint("ml/road_last.weights.h5", save_weights_only=True)
    for epochs, rate, all_layers in stages:
        encoder.trainable = all_layers
        schedule = keras.optimizers.schedules.CosineDecay(rate, epochs * len(data))
        model.compile(keras.optimizers.AdamW(schedule, weight_decay=1e-4), loss)
        model.optimizer.iterations.assign(
            done * len(data)
        )  # the learning rate goes on where it was
        watch = WatchEncoder(encoder, photos)
        model.fit(data, epochs=epochs, initial_epoch=done, callbacks=[watch, copy], verbose=2)


def fit_phone(photos: np.ndarray) -> np.ndarray:
    """Phone photos are square here. The app cuts the lower part, so the test does the same."""
    top = (photos.shape[1] - HEIGHT) * 2 // 3
    return photos[:, top : top + HEIGHT]


def predict(photos: np.ndarray) -> np.ndarray:
    session = load_road_model()
    return np.stack([ask_network(session, p)[0] for p in photos])


def compare(truth: np.ndarray, answer: np.ndarray) -> dict:
    """All pixels of all photos together."""
    both, one = (truth & answer).sum(), (truth | answer).sum()
    return {
        "iou": round(float(both / one), 4),
        "precision": round(float(both / max(answer.sum(), 1)), 4),
        "recall": round(float(both / truth.sum()), 4),
        "f1": round(float(2 * both / (truth.sum() + answer.sum())), 4),
    }


def compare_photos(truth: np.ndarray, answer: np.ndarray) -> dict:
    """Is there a pothole in the photo? This is the question of the app."""
    real = truth.any((1, 2))
    alarm = np.array([keep_large(mask)[1] > 0 for mask in answer])
    return {
        "photos": len(real),
        "with_pothole": int(real.sum()),
        "found": round(float(alarm[real].mean()), 4),
        "false_alarms": round(float(alarm[~real].mean()), 4) if (~real).any() else None,
    }


def check_india(rows: pd.DataFrame) -> pd.DataFrame:
    """One line per photo: is there a pothole in the answer, and how many pixels of cracks, for each limit?"""
    session, result = load_road_model(), []
    for row in rows.itertuples():
        answer = ask_network(session, read_india(row.photo, row.boxes)[0])[0]
        numbers = {("pothole", v): keep_large(answer[..., POTHOLE] >= v)[1] > 0 for v in CHOICES}
        result.append(numbers | {("crack", v): (answer[..., CRACK] >= v).sum() for v in CHOICES})
    return pd.DataFrame(result, index=rows.index)


def count_photos(real: pd.Series, alarm: pd.Series) -> dict:
    return {
        "photos": len(real),
        "with_damage": int(real.sum()),
        "found": round(float(alarm[real].mean()), 4),
        "false_alarms": round(float(alarm[~real].mean()), 4),
    }


def choose_limits(highway: tuple, india: pd.DataFrame, found: pd.DataFrame) -> list[float]:
    """Only with validation photos. Lane and cracks: the best F1 of the pixels. Potholes: the best
    difference between photos that are found and false alarms, because every alarm costs time. For cracks
    and potholes, highways and Indian streets count the same."""
    truth, answer = highway

    def pixels(kind: int, limit: float) -> float:
        return compare(truth[..., kind], answer[..., kind] >= limit)["f1"]

    def difference(result: dict) -> float:
        return result["found"] - result["false_alarms"]

    def cracks(limit: float) -> float:
        street = count_photos(india["has_crack"], found["crack", limit] >= MIN_CRACK)
        return pixels(CRACK, limit) + difference(street)

    def potholes(limit: float) -> float:
        photos = compare_photos(truth[..., POTHOLE], answer[..., POTHOLE] >= limit)
        street = count_photos(india["has_pothole"], found["pothole", limit])
        return difference(photos) + difference(street)

    return [
        max(CHOICES, key=rule) for rule in (lambda limit: pixels(ROAD, limit), cracks, potholes)
    ]


def main() -> None:
    keras.utils.set_random_seed(5)
    data = {}
    for name in ("highway", "phone"):
        rows = pd.read_csv(f"ml/{name}.csv")
        data[name] = (np.load(f"ml/{name}_photos.npy", mmap_mode="r"),
                      np.load(f"ml/{name}_masks.npy", mmap_mode="r"), rows)  # fmt: skip
    india = pd.read_csv("ml/india.csv")
    if "evaluate" in sys.argv:  # only measure the finished network
        return evaluate(
            data, india, json.loads((ARTIFACTS / "model_card.json").read_text())["weights"]
        )

    model, stages, done = build_model(*CROP), STAGES, 0
    if "continue" in sys.argv:  # the new layers already know their job: only the second stage
        stages, done = STAGES[1:], int(sys.argv[-1])
        if done:  # after a crash
            model.load_weights("ml/road_last.weights.h5")
        else:
            last = keras.models.load_model("ml/road.keras", compile=False)
            model.set_weights(last.get_weights())
    photos = data["highway"][0]
    crops = Crops(data["highway"], data["phone"], india)
    train(model, crops, photos[:: len(photos) // 16, : CROP[0], : CROP[1]], stages, done)

    # The same weights, but for complete photos
    large = build_model(HEIGHT, WIDTH)
    large.set_weights(model.get_weights())
    large.save("ml/road.keras")
    large.predict(np.zeros((1, HEIGHT, WIDTH, 3)), verbose=0)
    path = str(ARTIFACTS / "road.onnx")
    large.export(path, format="onnx", verbose=False)
    file = onnx.load(path)
    del file.graph.input[1:]
    onnx.save(file, path)
    evaluate(data, india, large.count_params())


def evaluate(data: dict, india: pd.DataFrame, weights: int) -> None:
    parts = {}
    for name, (photos, masks, rows) in data.items():
        for split in ("validation", "test"):
            where = np.flatnonzero(rows["split"] == split)
            truth, chosen = masks[where], photos[where]
            if name == "phone":
                truth, chosen = fit_phone(truth), fit_phone(chosen)
            parts[name, split] = (truth, predict(chosen))
    streets = {split: india[india["split"] == split] for split in ("validation", "test")}
    found = {split: check_india(rows) for split, rows in streets.items()}
    limits = choose_limits(
        parts["highway", "validation"], streets["validation"], found["validation"]
    )

    card = {"version": date.today().isoformat(), "weights": weights, "limits": limits}
    card["training"] = {
        name: int((rows["split"] == "training").sum())
        for name, rows in (
            ("highway", data["highway"][2]),
            ("phone", data["phone"][2]),
            ("india", india),
        )
    }
    for split in ("validation", "test"):
        truth, answer = parts["highway", split]
        alarm = answer >= np.array(limits)
        lane = truth[..., ROAD].sum((1, 2))
        shares = [m[..., CRACK].sum((1, 2)) / lane for m in (truth, alarm)]
        phone_truth, phone_answer = parts["phone", split]
        phone_alarm = phone_answer[..., POTHOLE] >= limits[POTHOLE]
        street, numbers = streets[split], found[split]
        card[split] = {
            "lane": compare(truth[..., ROAD], alarm[..., ROAD]),
            "cracks": compare(truth[..., CRACK], alarm[..., CRACK]),
            "crack_share_correlation": round(float(np.corrcoef(*shares)[0, 1]), 4),
            "potholes": compare(truth[..., POTHOLE], alarm[..., POTHOLE]),
            "potholes_phone": compare(phone_truth[..., 0], phone_alarm),
            "photos": compare_photos(truth[..., POTHOLE], alarm[..., POTHOLE]),
            "photos_phone": compare_photos(phone_truth[..., 0], phone_alarm),
            "photos_india": count_photos(
                street["has_pothole"], numbers["pothole", limits[POTHOLE]]
            ),
            "cracks_india": count_photos(
                street["has_crack"], numbers["crack", limits[CRACK]] >= MIN_CRACK
            ),
        }
    # The first network learned without Indian photos. The same test, for the comparison in the app
    card["version_1"] = json.loads(Path("ml/version_1.json").read_text())
    (ARTIFACTS / "model_card.json").write_text(json.dumps(card, indent=1))
    print(json.dumps(card, indent=1))


if __name__ == "__main__":
    main()
