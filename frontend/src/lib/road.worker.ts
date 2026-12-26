// Runs the network in the browser, in an own thread. So the video does not stop while it calculates.
import * as ort from "onnxruntime-web/wasm";
import wasmUrl from "onnxruntime-web/ort-wasm-simd-threaded.wasm?url";
import card from "../../../backend/app/ml/artifacts/model_card.json";
import modelUrl from "../../../backend/app/ml/artifacts/road.onnx?url";
import { HEIGHT, judge, WIDTH, type Limits } from "./road";

ort.env.wasm.wasmPaths = { wasm: wasmUrl };
ort.env.wasm.numThreads = 1; // more threads need special headers

const limits: Limits = { road: card.check.limit, pixels: card.limits };
const network = ort.InferenceSession.create(modelUrl);

self.onmessage = async ({ data }: MessageEvent<Uint8ClampedArray>) => {
  try {
    const rgb = new Float32Array(WIDTH * HEIGHT * 3);
    for (let i = 0; i < WIDTH * HEIGHT; i++)
      for (let c = 0; c < 3; c++) rgb[3 * i + c] = data[4 * i + c];
    const session = await network;
    const start = performance.now();
    const input = new ort.Tensor("float32", rgb, [1, HEIGHT, WIDTH, 3]);
    const output = await session.run({ [session.inputNames[0]]: input });
    const [pixels, road] = session.outputNames.map(
      (name) => output[name].data as Float32Array,
    );
    const milliseconds = Math.round(performance.now() - start);
    self.postMessage({ ...judge(pixels, road[0], limits), milliseconds });
  } catch {
    self.postMessage(null);
  }
};
