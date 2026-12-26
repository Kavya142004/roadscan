import { expect, test } from "vitest";
import cases from "../../../backend/tests/road_cases.json";
import { addFinding, type Finding } from "../lib/findings";
import { cut, HEIGHT, judge, keepLarge, rate, WIDTH } from "../lib/road";
import { metres, placeAt, readGpx } from "../lib/track";

test("follows the same rules as the server", () => {
  for (const { width, height, part } of cases.cut)
    expect(Object.values(cut(width, height))).toEqual(part);
  for (const { potholes, cracks, score } of cases.rate)
    expect(rate(potholes, cracks)).toBe(score);
  for (const { boxes, count, pixels } of cases.spots) {
    const mask = new Uint8Array(60 * 40);
    for (const [left, top, width, height] of boxes)
      for (let y = top; y < top + height; y++)
        mask.fill(1, y * 60 + left, y * 60 + left + width);
    const result = keepLarge(mask, 60);
    expect(result.count).toBe(count);
    expect(result.large.reduce((a, b) => a + b)).toBe(pixels);
  }
});

test("turns the numbers of the network into a score", () => {
  const answer = new Float32Array(WIDTH * HEIGHT * 3);
  for (let y = 100; y < 150; y++)
    for (let x = 100; x < 200; x++) answer[3 * (y * WIDTH + x) + 2] = 0.9; // a pothole
  answer[3 * 10 + 1] = 0.9; // one pixel of a crack
  const limits = { road: 0.5, pixels: [0.5, 0.5, 0.5] };
  const look = judge(answer, 0.8, limits);
  expect(look).toMatchObject({ isRoad: true, potholes: 1, score: 52 });
  expect([look.marks[10], look.marks[120 * WIDTH + 150]]).toEqual([1, 2]);
  expect(judge(answer, 0.2, limits).isRoad).toBe(false);
});

const gpx = (points: string) =>
  `<?xml version="1.0"?><gpx><trk><trkseg>${points}</trkseg></trk></gpx>`;

test("finds the place of the car in a GPX file", () => {
  const track = readGpx(
    gpx(`<trkpt lat="21.14" lon="79.08"><time>2026-12-01T10:00:00Z</time></trkpt>
      <trkpt lat="21.15" lon="79.08"><time>2026-12-01T10:00:10Z</time></trkpt>`),
  );
  expect(placeAt(track, 0)).toEqual({ latitude: 21.14, longitude: 79.08 });
  expect(placeAt(track, 5)!.latitude).toBeCloseTo(21.145);
  expect(placeAt(track, 11)).toBeNull();
  expect(metres(track[0], track[1])).toBeCloseTo(1112, 0);
  expect(() => readGpx(gpx('<trkpt lat="1" lon="2" />'))).toThrow("no track");
  expect(() => readGpx("no xml")).toThrow("no track");
});

test("keeps the worst picture of each place", () => {
  const finding = (id: string, latitude: number, score: number) =>
    ({ id, latitude, longitude: 79.08, score }) as Finding;
  const first = addFinding([], finding("a", 21.14, 30));
  const worse = addFinding(first.list, finding("b", 21.14005, 60)); // 6 metres later
  expect(worse.list.map((f) => f.id)).toEqual(["b"]);
  expect(worse.replaced?.id).toBe("a");
  const better = addFinding(worse.list, finding("c", 21.14, 40));
  expect(better.list.map((f) => f.id)).toEqual(["b"]);
  expect(better.replaced?.id).toBe("c");
  expect(addFinding(worse.list, finding("d", 21.141, 40)).list).toHaveLength(2);
});
