// The rules after the network, the same as in backend/app/ml/road.py. A test with shared examples compares both.

export const HEIGHT = 416;
export const WIDTH = 672;
const SMALLEST = 200; // pixels of a pothole, smaller spots were mostly false alarms
const [ROAD, CRACK, POTHOLE] = [0, 1, 2];

export type Limits = { road: number; pixels: number[] };
export type Look = {
  isRoad: boolean;
  potholes: number;
  score: number;
  /** For each pixel: 0 nothing, 1 crack, 2 pothole */
  marks: Uint8Array;
};

/** The part with the same shape as the training photos. In a high picture the road is below. */
export function cut(width: number, height: number) {
  if (height * WIDTH > width * HEIGHT) {
    const part = Math.floor((width * HEIGHT) / WIDTH);
    const top = Math.floor(((height - part) * 2) / 3);
    return { left: 0, top, width, height: part };
  }
  const part = Math.floor((height * WIDTH) / HEIGHT);
  return { left: Math.floor((width - part) / 2), top: 0, width: part, height };
}

/** Removes small spots and counts the others. Pixels that touch each other are one spot. */
export function keepLarge(
  mask: Uint8Array,
  width: number,
  smallest = SMALLEST,
) {
  const seen = new Uint8Array(mask.length);
  const large = new Uint8Array(mask.length);
  let count = 0;
  for (let start = 0; start < mask.length; start++) {
    if (!mask[start] || seen[start]) continue;
    const spot = [start];
    seen[start] = 1;
    for (let i = 0; i < spot.length; i++) {
      const x = spot[i] % width;
      for (const down of [-width, 0, width])
        for (const right of [-1, 0, 1]) {
          const next = spot[i] + down + right;
          const outside = x + right < 0 || x + right >= width;
          if (outside || !mask[next] || seen[next]) continue;
          seen[next] = 1;
          spot.push(next);
        }
    }
    if (spot.length < smallest) continue;
    count++;
    for (const pixel of spot) large[pixel] = 1;
  }
  return { large, count };
}

/** 0 is a good road, 100 is very bad. */
export function rate(potholeShare: number, crackShare: number) {
  let score = 250 * crackShare;
  if (potholeShare > 0) score += 25 + 750 * potholeShare;
  return Math.min(100, Math.round(score));
}

/** `answer` has three probabilities for each pixel: road, crack, pothole. */
export function judge(
  answer: Float32Array,
  isRoad: number,
  limits: Limits,
): Look {
  const size = answer.length / 3;
  const spots = new Uint8Array(size);
  const marks = new Uint8Array(size);
  let road = 0;
  let cracks = 0;
  for (let i = 0; i < size; i++) {
    if (answer[3 * i + ROAD] >= limits.pixels[ROAD]) road++;
    if (answer[3 * i + POTHOLE] >= limits.pixels[POTHOLE]) spots[i] = 1;
    if (answer[3 * i + CRACK] >= limits.pixels[CRACK]) {
      marks[i] = CRACK;
      cracks++;
    }
  }
  const { large, count } = keepLarge(spots, WIDTH);
  let holes = 0;
  for (let i = 0; i < size; i++)
    if (large[i]) {
      marks[i] = POTHOLE;
      holes++;
    }
  // From close up the lane is not visible, then half of the picture counts as road.
  const area = Math.max(road, size / 2);
  const score = rate(Math.min(holes / area, 1), Math.min(cracks / area, 1));
  return { isRoad: isRoad >= limits.road, potholes: count, score, marks };
}
