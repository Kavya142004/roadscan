"""Finds the road, cracks and potholes in a photo. The network gives an answer for every pixel."""

import json
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import cv2
import numpy as np
import onnxruntime

ARTIFACTS = Path(__file__).parent / "artifacts"
HEIGHT, WIDTH = 416, 672
ROAD, CRACK, POTHOLE = range(3)
SMALLEST = 200  # pixels of a pothole, smaller spots were mostly false alarms
COLORS = {CRACK: (0, 176, 255), POTHOLE: (60, 20, 230)}  # blue, green, red


@dataclass
class RoadResult:
    pothole_share: float  # of the road, 0 to 1
    crack_share: float
    potholes: int
    score: int
    masks: np.ndarray  # height x width x 3, true or false


@cache
def load_road_model() -> onnxruntime.InferenceSession:
    return onnxruntime.InferenceSession(ARTIFACTS / "road.onnx", providers=["CPUExecutionProvider"])


@cache
def load_model_card() -> dict:
    return json.loads((ARTIFACTS / "model_card.json").read_text())


def ask_network(session: onnxruntime.InferenceSession, rgb: np.ndarray) -> list[np.ndarray]:
    """Three probabilities for every pixel of a small RGB picture, and one for "this is a road"."""
    answers = session.run(None, {session.get_inputs()[0].name: rgb[None].astype(np.float32)})
    return [answer[0] for answer in answers]


def cut(photo: np.ndarray) -> np.ndarray:
    """The part with the same shape as the training photos. In a high photo the road is below."""
    height, width = photo.shape[:2]
    if height * WIDTH > width * HEIGHT:
        new = width * HEIGHT // WIDTH
        top = (height - new) * 2 // 3
        return photo[top : top + new]
    new = height * WIDTH // HEIGHT
    left = (width - new) // 2
    return photo[:, left : left + new]


def keep_large(mask: np.ndarray) -> tuple[np.ndarray, int]:
    """The spots that are large enough for a pothole, and how many there are."""
    count, places, sizes, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8))
    large = [i for i in range(1, count) if sizes[i, cv2.CC_STAT_AREA] >= SMALLEST]
    return np.isin(places, large), len(large)


def rate(pothole_share: float, crack_share: float) -> int:
    """0 is a good road, 100 is very bad. Every pothole is dangerous, so it starts at 25 points."""
    score = 250 * crack_share
    if pothole_share > 0:
        score += 25 + 750 * pothole_share
    return min(100, round(score))


def check_road(photo: np.ndarray) -> RoadResult | None:
    """Takes a photo from cut(). None means that there is no road in it."""
    small = cv2.resize(photo, (WIDTH, HEIGHT), interpolation=cv2.INTER_AREA)
    card = load_model_card()
    answer, is_road = ask_network(load_road_model(), cv2.cvtColor(small, cv2.COLOR_BGR2RGB))
    if is_road[0] < card["check"]["limit"]:
        return None
    masks = answer >= np.array(card["limits"])
    masks[..., POTHOLE], potholes = keep_large(masks[..., POTHOLE])

    # In a photo from close up the lane is not visible, then half of the photo counts as road.
    road = max(masks[..., ROAD].mean(), 0.5) * HEIGHT * WIDTH
    pothole_share = min(float(masks[..., POTHOLE].sum() / road), 1.0)
    crack_share = min(float(masks[..., CRACK].sum() / road), 1.0)
    score = rate(pothole_share, crack_share)
    return RoadResult(pothole_share, crack_share, potholes, score, masks)


def draw(photo: np.ndarray, masks: np.ndarray) -> np.ndarray:
    result = photo.copy()
    for kind, color in COLORS.items():
        mask = cv2.resize(masks[..., kind].astype(np.uint8), photo.shape[1::-1], interpolation=0)
        area = mask == 1
        result[area] = (0.55 * result[area] + 0.45 * np.array(color)).astype(np.uint8)
        lines, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        cv2.drawContours(result, lines, -1, color, 2)
    return result
