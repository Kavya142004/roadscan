// Where was the car? Positions come from the device or from a GPX file, the format of almost every GPS app.

export type Place = { latitude: number; longitude: number };
export type TrackPoint = Place & { seconds: number };

const EARTH = 6_371_000; // metres
const radians = (degrees: number) => (degrees * Math.PI) / 180;

/** Metres between two places. For short ways the earth is flat enough. */
export function metres(a: Place, b: Place) {
  const x =
    radians(b.longitude - a.longitude) *
    Math.cos(radians((a.latitude + b.latitude) / 2));
  return EARTH * Math.hypot(x, radians(b.latitude - a.latitude));
}

/** Points of a GPX file. The first point is second 0. */
export function readGpx(text: string): TrackPoint[] {
  const file = new DOMParser().parseFromString(text, "application/xml");
  const points = [...file.getElementsByTagName("trkpt")]
    .map((point) => ({
      latitude: Number(point.getAttribute("lat")),
      longitude: Number(point.getAttribute("lon")),
      seconds:
        Date.parse(point.getElementsByTagName("time")[0]?.textContent ?? "") /
        1000,
    }))
    .filter((p) => [p.latitude, p.longitude, p.seconds].every(Number.isFinite))
    .sort((a, b) => a.seconds - b.seconds);
  if (points.length < 2)
    throw new Error("This GPX file has no track with times.");
  const start = points[0].seconds;
  return points.map((point) => ({ ...point, seconds: point.seconds - start }));
}

/** The place at a moment, between two points in a straight line. Null before the start and after the end. */
export function placeAt(track: TrackPoint[], seconds: number): Place | null {
  const next = track.findIndex((point) => point.seconds >= seconds);
  if (next < 0 || seconds < 0) return null;
  const [a, b] = [track[Math.max(next - 1, 0)], track[next]];
  const part = b === a ? 0 : (seconds - a.seconds) / (b.seconds - a.seconds);
  return {
    latitude: a.latitude + part * (b.latitude - a.latitude),
    longitude: a.longitude + part * (b.longitude - a.longitude),
  };
}
