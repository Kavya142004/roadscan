import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Camera, Film, Play, Send, Square, Trash2 } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { RoadMap } from "../components/RoadMap";
import {
  Badge,
  Button,
  Card,
  FormError,
  PageHeader,
  Select,
} from "../components/ui";
import { useUser } from "../lib/auth";
import {
  addFinding,
  forgetFinding,
  keepFinding,
  sendFinding,
  waitingFindings,
  type Finding,
} from "../lib/findings";
import { levelOf, levels, place as showPlace } from "../lib/roads";
import { readGpx, type TrackPoint } from "../lib/track";
import { useDrive, type Source } from "../lib/useDrive";

function FindingRow({
  finding,
  onDelete,
}: {
  finding: Finding;
  onDelete: () => void;
}) {
  const url = useMemo(
    () => URL.createObjectURL(finding.photo),
    [finding.photo],
  );
  useEffect(() => () => URL.revokeObjectURL(url), [url]);
  const level = levels[levelOf(finding.score)];
  return (
    <li className="flex items-center gap-3 py-3">
      <img
        src={url}
        alt=""
        className="h-14 w-22 shrink-0 rounded-control object-cover"
      />
      <div className="min-w-0 flex-1">
        <p className="flex flex-wrap items-center gap-2 font-bold">
          {finding.score} points <Badge tone={level.tone}>{level.label}</Badge>
        </p>
        <p className="truncate text-sm text-muted">
          {showPlace(finding.latitude, finding.longitude)}
        </p>
      </div>
      <Button
        small
        variant="ghost"
        aria-label="Delete this photo"
        onClick={onDelete}
      >
        <Trash2 className="size-4" aria-hidden />
      </Button>
    </li>
  );
}

export function DrivePage() {
  const user = useUser();
  const queries = useQueryClient();
  const video = useRef<HTMLVideoElement>(null);
  const result = useRef<HTMLCanvasElement>(null);
  const [source, setSource] = useState<Source>("camera");
  const [file, setFile] = useState<Blob | null>(null);
  const [track, setTrack] = useState<TrackPoint[]>([]);
  const [trackError, setTrackError] = useState("");
  const [lowest, setLowest] = useState("25");
  const [findings, setFindings] = useState<Finding[]>([]);
  const list = useRef<Finding[]>([]);

  const change = useCallback((next: Finding[]) => {
    list.current = next;
    setFindings(next);
  }, []);
  useEffect(() => {
    waitingFindings(user.id).then(change, () => {}); // a private window may have no database
  }, [user.id, change]);

  const onFinding = useCallback(
    (finding: Finding) => {
      const { list: next, replaced } = addFinding(list.current, finding);
      if (replaced === finding) return;
      change(next);
      keepFinding(finding).catch(() => {});
      if (replaced) forgetFinding(replaced.id).catch(() => {});
    },
    [change],
  );
  const drive = useDrive({
    video,
    result,
    source,
    track,
    userId: user.id,
    lowest: Number(lowest),
    onFinding,
  });

  const send = useMutation({
    mutationFn: async () => {
      for (const finding of list.current) {
        await sendFinding(finding);
        change(list.current.filter((other) => other.id !== finding.id));
      }
    },
    onSettled: () => void queries.invalidateQueries(),
  });

  const address = useMemo(
    () => (file ? URL.createObjectURL(file) : undefined),
    [file],
  );
  useEffect(
    () => () => void (address && URL.revokeObjectURL(address)),
    [address],
  );

  function choose(next: Source) {
    drive.stop();
    setSource(next);
  }

  async function openTrack(gpx: Blob | undefined) {
    setTrackError("");
    if (!gpx) return;
    try {
      setTrack(readGpx(await gpx.text()));
    } catch (error) {
      setTrack([]);
      setTrackError((error as Error).message);
    }
  }

  async function useExample() {
    choose("video");
    const [movie, gpx] = await Promise.all(
      ["/example-drive.webm", "/example-drive.gpx"].map(async (path) =>
        (await fetch(path)).blob(),
      ),
    );
    setFile(movie);
    await openTrack(gpx);
  }

  const { seen } = drive;
  return (
    <>
      <PageHeader
        title="Drive mode"
        subtitle="Fix the phone behind the windscreen, or take the video of a dashcam. The app looks at the road every two seconds and keeps the damaged places."
      />
      <div className="grid grid-cols-1 items-start gap-5 xl:grid-cols-[1.5fr_1fr] *:min-w-0">
        <Card title="Road">
          <div className="mb-4 flex flex-wrap gap-2">
            <Button
              small
              variant={source === "camera" ? "primary" : "secondary"}
              aria-pressed={source === "camera"}
              onClick={() => choose("camera")}
            >
              <Camera className="size-4" aria-hidden /> Camera
            </Button>
            <Button
              small
              variant={source === "video" ? "primary" : "secondary"}
              aria-pressed={source === "video"}
              onClick={() => choose("video")}
            >
              <Film className="size-4" aria-hidden /> Video
            </Button>
            <Button small variant="ghost" onClick={() => void useExample()}>
              Use an example
            </Button>
          </div>
          {source === "video" && (
            <div className="mb-4 grid gap-4 sm:grid-cols-2">
              <label className="block text-sm font-bold">
                Video of the road
                <input
                  type="file"
                  accept="video/*"
                  className="mt-1 block w-full text-sm font-normal"
                  onChange={(event) => setFile(event.target.files?.[0] ?? null)}
                />
              </label>
              <label className="block text-sm font-bold">
                GPS track (GPX)
                <input
                  type="file"
                  accept=".gpx"
                  className="mt-1 block w-full text-sm font-normal"
                  onChange={(event) => void openTrack(event.target.files?.[0])}
                />
              </label>
              <p className="text-sm text-muted sm:col-span-2">
                {track.length > 0
                  ? `Track with ${track.length} points. Its first point belongs to the start of the video.`
                  : "Without a track the app shows the damage, but it cannot keep a place."}
              </p>
              <FormError>{trackError}</FormError>
            </div>
          )}
          <div className="grid gap-3 md:grid-cols-2">
            <video
              ref={video}
              key={source}
              src={source === "video" ? address : undefined}
              muted
              playsInline
              onEnded={drive.stop}
              aria-label="Video"
              className="aspect-[672/416] w-full rounded-control bg-black object-cover"
            />
            <canvas
              ref={result}
              aria-label="Last picture with marked damage"
              className="aspect-[672/416] w-full rounded-control bg-hover"
            />
          </div>
          <FormError>{drive.error}</FormError>
          <div className="mt-4 flex flex-wrap items-end gap-3">
            {drive.running ? (
              <Button variant="danger" onClick={drive.stop}>
                <Square className="size-4" aria-hidden /> Stop
              </Button>
            ) : (
              <Button
                disabled={source === "video" && !file}
                onClick={() => void drive.start()}
              >
                <Play className="size-4" aria-hidden /> Start
              </Button>
            )}
            <Select
              label="Keep places from"
              value={lowest}
              onChange={(event) => setLowest(event.target.value)}
              options={[
                { value: "8", label: "Early damage (8 points)" },
                { value: "25", label: "Damaged (25 points)" },
                { value: "50", label: "Dangerous (50 points)" },
              ]}
            />
          </div>
          <p className="mt-4 text-muted" role="status">
            {!seen
              ? "The network runs on your device. The video is never sent."
              : [
                  `${drive.pictures} pictures`,
                  seen.isRoad
                    ? `last one ${seen.score} points`
                    : "no road in the last one",
                  seen.place
                    ? showPlace(seen.place.latitude, seen.place.longitude)
                    : "no exact position",
                  `${seen.milliseconds} ms`,
                ].join(", ")}
          </p>
        </Card>
        <Card title={`Damaged places (${findings.length})`}>
          {findings.length > 0 && (
            <RoadMap
              label="Places of this drive"
              spots={findings}
              className="mb-4 h-56"
            />
          )}
          {findings.length === 0 ? (
            <p className="text-muted">
              Nothing yet. Damaged places appear here, and you decide which ones
              are reported.{" "}
              <Link className="underline" to="/app/scans">
                Reported photos
              </Link>
            </p>
          ) : (
            <>
              <Button loading={send.isPending} onClick={() => send.mutate()}>
                <Send className="size-4" aria-hidden /> Report all{" "}
                {findings.length}
              </Button>
              <FormError>
                {send.error &&
                  "Not everything was sent. The photos stay on this device."}
              </FormError>
              <ul className="mt-3 max-h-120 divide-y divide-line overflow-y-auto border-t border-line">
                {findings.map((finding) => (
                  <FindingRow
                    key={finding.id}
                    finding={finding}
                    onDelete={() => {
                      change(
                        list.current.filter((other) => other.id !== finding.id),
                      );
                      forgetFinding(finding.id).catch(() => {});
                    }}
                  />
                ))}
              </ul>
              <p className="mt-3 text-sm text-muted">
                Photos can show people and cars. Look at them before you report
                them.
              </p>
            </>
          )}
        </Card>
      </div>
    </>
  );
}
