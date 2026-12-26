import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { api } from "../lib/api";
import type { Scan } from "../lib/roads";
import { Button, cx } from "./ui";

type Props = { path: string; alt: string; className?: string };

/** Photos are private, so they need the access token. An <img> alone cannot send it. */
export function Photo({ path, alt, className }: Props) {
  const photo = useQuery({
    queryKey: ["photo", path],
    queryFn: () => api.blob(path),
    staleTime: Infinity,
  });
  const [url, setUrl] = useState("");
  useEffect(() => {
    if (!photo.data) return;
    const objectUrl = URL.createObjectURL(photo.data);
    setUrl(objectUrl);
    return () => URL.revokeObjectURL(objectUrl);
  }, [photo.data]);
  if (!url)
    return (
      <div className={cx("aspect-8/5 w-full bg-hover", className)}>
        {photo.isError && (
          <p className="p-4 text-muted">The photo could not be loaded.</p>
        )}
      </div>
    );
  return (
    <img src={url} alt={alt} className={cx("aspect-8/5 w-full", className)} />
  );
}

/** The photo with the answer of the network. One click shows it without the colors. */
export function ScanPhoto({ scan }: { scan: Scan }) {
  const [plain, setPlain] = useState(false);
  return (
    <figure>
      <Photo
        path={`/scans/${scan.id}/${plain ? "photo" : "overlay"}`}
        alt={plain ? "Photo of the road" : "Photo with marked damage"}
        className="rounded-card"
      />
      <figcaption className="mt-3 flex flex-wrap items-center gap-x-5 gap-y-2 text-sm">
        <Legend />
        <Button
          small
          variant="secondary"
          className="ml-auto"
          aria-pressed={plain}
          onClick={() => setPlain(!plain)}
        >
          {plain ? "Show the marks" : "Hide the marks"}
        </Button>
      </figcaption>
    </figure>
  );
}

export function Legend() {
  return (
    <>
      <span className="flex items-center gap-2">
        <span className="size-3 rounded-full bg-[#e6143c]" /> Pothole
      </span>
      <span className="flex items-center gap-2">
        <span className="size-3 rounded-full bg-[#ffb000]" /> Crack
      </span>
    </>
  );
}
