"""Reads the place where a photo was taken. Phones save it in the picture (EXIF)."""

import io

from PIL import Image

GPS = 0x8825


def to_degrees(values, side: str) -> float:
    degrees, minutes, seconds = (float(v) for v in values)
    value = degrees + minutes / 60 + seconds / 3600
    return -value if side in ("S", "W") else value


def read_place(photo: bytes) -> tuple[float, float] | None:
    try:
        with Image.open(io.BytesIO(photo)) as image:
            gps = image.getexif().get_ifd(GPS)
        latitude, longitude = to_degrees(gps[2], gps[1]), to_degrees(gps[4], gps[3])
    except Exception:  # no or broken GPS data is normal
        return None
    if (latitude, longitude) == (0, 0) or abs(latitude) > 90 or abs(longitude) > 180:
        return None
    return latitude, longitude
