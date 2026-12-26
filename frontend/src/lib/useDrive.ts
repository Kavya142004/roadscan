import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type RefObject,
} from "react";
import type { Finding } from "./findings";
import { cut, HEIGHT, WIDTH, type Look } from "./road";
import { placeAt, type Place, type TrackPoint } from "./track";

const PAUSE = 2000; // milliseconds between two pictures
const OLD = 5000; // a position from the device is useful for this long
const BAD = 30; // metres, less exact positions are not used
const PHOTO = 1200; // pixels, width of a saved photo

export type Source = "camera" | "video";
type Answer = Look & { milliseconds: number };
export type Seen = Answer & { place: Place | null };

/** Two random halves are enough here. crypto.randomUUID only exists on HTTPS pages. */
const newId = () => [...crypto.getRandomValues(new Uint32Array(3))].join("-");

/** Colors every damaged pixel over the picture. */
function drawMarks(
  canvas: HTMLCanvasElement,
  picture: HTMLCanvasElement,
  marks: Uint8Array,
) {
  canvas.width = WIDTH;
  canvas.height = HEIGHT;
  const pen = canvas.getContext("2d")!;
  pen.drawImage(picture, 0, 0, WIDTH, HEIGHT);
  const image = pen.getImageData(0, 0, WIDTH, HEIGHT);
  const colors = [null, [255, 176, 0], [230, 20, 60]];
  marks.forEach((mark, i) => {
    const color = colors[mark];
    if (color)
      for (let c = 0; c < 3; c++)
        image.data[4 * i + c] = 0.45 * image.data[4 * i + c] + 0.55 * color[c];
  });
  pen.putImageData(image, 0, 0);
}

/**
 * Looks at the running video every two seconds. The network runs in the browser, so no video leaves the device.
 * `onFinding` gets every picture with a place and at least `lowest` points.
 */
export function useDrive(options: {
  video: RefObject<HTMLVideoElement | null>;
  result: RefObject<HTMLCanvasElement | null>;
  source: Source;
  track: TrackPoint[];
  userId: string;
  lowest: number;
  onFinding: (finding: Finding) => void;
}) {
  const [running, setRunning] = useState(false);
  const [error, setError] = useState("");
  const [seen, setSeen] = useState<Seen | null>(null);
  const [pictures, setPictures] = useState(0);
  const latest = useRef(options);
  useEffect(() => {
    latest.current = options;
  });

  const stop = useCallback(() => {
    const video = latest.current.video.current;
    video?.pause();
    if (video?.srcObject) {
      (video.srcObject as MediaStream)
        .getTracks()
        .forEach((track) => track.stop());
      video.srcObject = null;
    }
    setRunning(false);
  }, []);

  async function start() {
    const video = options.video.current!;
    setError("");
    setPictures(0);
    try {
      if (options.source === "camera")
        video.srcObject = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: "environment", width: { ideal: 1280 } },
        });
      await video.play();
      setRunning(true);
    } catch {
      setError(
        options.source === "video"
          ? "The browser cannot play this video. MP4 (H.264) and WebM work almost everywhere."
          : window.isSecureContext
            ? "No camera. Allow it in the browser and try again."
            : "Browsers allow the camera only on HTTPS pages. The address is on the page Settings.",
      );
    }
  }

  useEffect(() => {
    if (!running) return;
    const worker = new Worker(new URL("./road.worker.ts", import.meta.url), {
      type: "module",
    });
    let waiting: ((answer: Answer | null) => void) | null = null;
    worker.onmessage = ({ data }) => waiting?.(data);
    worker.onerror = () => waiting?.(null);
    let position: GeolocationPosition | null = null;
    const watch =
      latest.current.source === "camera"
        ? navigator.geolocation?.watchPosition(
            (now) => (position = now),
            () => (position = null),
            { enableHighAccuracy: true },
          )
        : undefined;

    function whereAmI(): Place | null {
      const { source, track, video } = latest.current;
      if (source === "video") return placeAt(track, video.current!.currentTime);
      if (!position || Date.now() - position.timestamp > OLD) return null;
      const { latitude, longitude, accuracy } = position.coords;
      return accuracy > BAD ? null : { latitude, longitude };
    }

    async function look() {
      const video = latest.current.video.current;
      if (waiting || !video?.videoWidth || video.paused) return;
      const place = whereAmI();
      const taken_at = new Date().toISOString();
      const part = cut(video.videoWidth, video.videoHeight);
      const photo = document.createElement("canvas");
      photo.width = Math.min(part.width, PHOTO);
      photo.height = Math.round((photo.width * HEIGHT) / WIDTH);
      const { left, top, width, height } = part;
      photo
        .getContext("2d")!
        .drawImage(
          video,
          left,
          top,
          width,
          height,
          0,
          0,
          photo.width,
          photo.height,
        );
      const small = document.createElement("canvas");
      small.width = WIDTH;
      small.height = HEIGHT;
      const pen = small.getContext("2d")!;
      pen.imageSmoothingQuality = "high";
      pen.drawImage(photo, 0, 0, WIDTH, HEIGHT);
      const { data } = pen.getImageData(0, 0, WIDTH, HEIGHT);
      const answer = await new Promise<Answer | null>((resolve) => {
        waiting = resolve;
        worker.postMessage(data, [data.buffer]);
      });
      waiting = null;
      if (!answer) {
        setError("The network does not run in this browser.");
        stop();
        return;
      }
      setPictures((count) => count + 1);
      setSeen({ ...answer, place });
      const { result, lowest, userId, onFinding } = latest.current;
      if (result.current) drawMarks(result.current, small, answer.marks);
      if (!place || !answer.isRoad || answer.score < lowest) return;
      const { score, potholes } = answer;
      photo.toBlob(
        (blob) =>
          blob &&
          onFinding({
            id: newId(),
            user_id: userId,
            ...place,
            score,
            potholes,
            photo: blob,
            taken_at,
          }),
        "image/jpeg",
        0.9,
      );
    }

    void look();
    const timer = setInterval(() => void look(), PAUSE);
    return () => {
      clearInterval(timer);
      worker.terminate();
      if (watch !== undefined) navigator.geolocation.clearWatch(watch);
    };
  }, [running, stop]);

  useEffect(() => stop, [stop]); // the camera goes off when the page is closed
  return { running, start, stop, error, seen, pictures };
}
