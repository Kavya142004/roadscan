"""Makes the example of the drive mode: a video and a GPS track.

    python -m ml.prepare_drive <folder of the Indian photos, "India/images">

The video is a row of single test photos, because no free dashcam video of a damaged Indian road was
found. The track is an example on a real street of Nagpur: the photos were not taken there. Needs ffmpeg.
"""

import json
import subprocess
import sys
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np

PUBLIC = Path("../frontend/public")
# Test photos without readable number plates and without people near the camera
PHOTOS = [8703, 9401, 9612, 8893, 9180, 9258, 9339, 8984, 8828, 8826, 9582, 9817, 8906, 9142]
SECONDS = 2.5  # for each photo
SPEED = 14  # metres per second, 50 km/h
METRES = np.array([103_800, 111_200])  # one degree of longitude and latitude in Nagpur


def make_video(folder: Path) -> None:
    with tempfile.NamedTemporaryFile("w", suffix=".txt") as file:
        for number in [*PHOTOS, PHOTOS[-1]]:  # ffmpeg needs the last one twice
            file.write(f"file '{(folder / f'India_{number:06}.jpg').resolve()}'\n")
            file.write(f"duration {SECONDS}\n")
        file.flush()
        command = [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            file.name,
        ]
        command += ["-t", str(len(PHOTOS) * SECONDS), "-vf", "fps=8", "-c:v", "libvpx-vp9"]
        command += [
            "-crf",
            "32",
            "-b:v",
            "0",
            "-pix_fmt",
            "yuv420p",
            str(PUBLIC / "example-drive.webm"),
        ]
        subprocess.run(command, check=True)


def make_track() -> None:
    """Drives along a long straight street with a constant speed, one point per second."""
    streets = json.loads((PUBLIC / "streets.json").read_text())["features"]
    way = len(PHOTOS) * SECONDS * SPEED + 50
    for street in streets:
        for line in street["geometry"]["coordinates"]:
            points = np.array(line)[:, :2]
            steps = np.linalg.norm(np.diff(points, axis=0) * METRES, axis=1)
            middle = points.mean(0)
            inside = 79.066 < middle[0] < 79.094 and 21.129 < middle[1] < 21.149
            if street["properties"]["size"] >= 2 and steps.sum() > way and inside:
                break
        else:
            continue
        break
    else:
        raise SystemExit("No street is long enough.")
    done = np.concatenate([[0], np.cumsum(steps)])
    start = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
    rows = []
    for second in range(int(len(PHOTOS) * SECONDS) + 2):
        lon, lat = (np.interp(second * SPEED, done, points[:, i]) for i in (0, 1))
        time = (start + timedelta(seconds=second)).strftime("%Y-%m-%dT%H:%M:%SZ")
        rows.append(f'<trkpt lat="{lat:.6f}" lon="{lon:.6f}"><time>{time}</time></trkpt>')
    (PUBLIC / "example-drive.gpx").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<gpx version="1.1" creator="RoadScan" xmlns="http://www.topografix.com/GPX/1/1">\n'
        "<trk><name>Example drive</name><trkseg>\n" + "\n".join(rows) + "\n</trkseg></trk></gpx>\n"
    )


if __name__ == "__main__":
    make_video(Path(sys.argv[1]))
    make_track()
