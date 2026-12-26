"""Opens uploaded photos safely."""

import io

import cv2
import numpy as np
from PIL import Image, ImageOps

MAX_PIXELS = 40_000_000
MAX_SIDE = 900


class PhotoError(Exception):
    """The file cannot be used. The message is shown to the user."""


def read_photo(data: bytes) -> np.ndarray:
    try:
        with Image.open(io.BytesIO(data), formats=("JPEG", "PNG", "WEBP")) as image:
            if image.width * image.height > MAX_PIXELS:
                raise PhotoError("The photo has more than 40 megapixels.")
            rgb = np.asarray(ImageOps.exif_transpose(image).convert("RGB"))
    except PhotoError:
        raise
    except Exception as error:
        raise PhotoError("Use a JPG, PNG or WebP photo.") from error
    if min(rgb.shape[:2]) < 60:
        raise PhotoError("The photo is too small. It needs at least 60 x 60 pixels.")
    scale = min(MAX_SIDE / max(rgb.shape[:2]), 1)
    small = cv2.resize(rgb, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    return cv2.cvtColor(small, cv2.COLOR_RGB2BGR)


def to_jpeg(image: np.ndarray) -> bytes:
    return cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 88])[1].tobytes()
