import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Camera, LocateFixed } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { RoadMap, type Place } from "../components/RoadMap";
import { Button, Card, FormError, PageHeader } from "../components/ui";
import { api } from "../lib/api";
import { place as showPlace, type Scan } from "../lib/roads";

export function CheckPage() {
  const navigate = useNavigate();
  const queries = useQueryClient();
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState("");
  const [place, setPlace] = useState<Place | null>(null);
  const [locating, setLocating] = useState("");
  const pick = useCallback((chosen: Place) => setPlace(chosen), []);

  const check = useMutation({
    mutationFn: () => {
      const form = new FormData();
      form.append("file", file!);
      if (place) {
        form.append("latitude", String(place.latitude));
        form.append("longitude", String(place.longitude));
      }
      return api.post<Scan>("/scans", form);
    },
    onSuccess: (scan) => {
      void queries.invalidateQueries();
      navigate(`/app/scans/${scan.id}`);
    },
  });

  useEffect(() => {
    if (!file) return;
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  function choose(chosen: File | undefined) {
    if (chosen) setFile(chosen);
    check.reset();
  }

  async function tryExample() {
    const photo = await (await fetch("/example.jpg")).blob();
    choose(new File([photo], "example.jpg", { type: "image/jpeg" }));
    setPlace({ latitude: 21.1402, longitude: 79.0785 });
  }

  function locate() {
    setLocating("Looking for your position…");
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        setPlace({ latitude: coords.latitude, longitude: coords.longitude });
        setLocating("");
      },
      () => setLocating("No position. Click the place on the map."),
      { enableHighAccuracy: true, timeout: 10_000 },
    );
  }

  return (
    <>
      <PageHeader
        title="Check a road"
        subtitle="Take the photo in the direction of the road, with the lane in the middle."
      />
      <div className="grid gap-5 lg:grid-cols-2 *:min-w-0">
        <Card title="Photo">
          <label className="flex aspect-8/5 cursor-pointer flex-col items-center justify-center overflow-hidden rounded-card border-2 border-dashed border-line-strong bg-hover text-center has-focus-visible:outline-3 has-focus-visible:outline-focus">
            <input
              type="file"
              accept="image/jpeg,image/png,image/webp"
              className="sr-only"
              onChange={(event) => choose(event.target.files?.[0])}
            />
            {preview ? (
              <img
                src={preview}
                alt="Your photo"
                className="size-full object-cover"
              />
            ) : (
              <>
                <Camera className="mb-3 size-9" strokeWidth={1.5} aria-hidden />
                <b>Take or choose a photo</b>
                <span className="mt-1 text-sm text-muted">
                  JPG, PNG or WebP
                </span>
              </>
            )}
          </label>
          <FormError>{check.error?.message}</FormError>
          <div className="mt-5 flex flex-wrap gap-2">
            <Button
              disabled={!file || check.isPending}
              onClick={() => check.mutate()}
            >
              {check.isPending ? "Looking for damage…" : "Find damage"}
            </Button>
            <Button variant="ghost" onClick={() => void tryExample()}>
              Use an example
            </Button>
          </div>
        </Card>
        <Card
          title="Where is it?"
          action={
            <Button small variant="secondary" onClick={locate}>
              <LocateFixed className="size-4" aria-hidden /> My position
            </Button>
          }
        >
          <RoadMap
            label="Click to choose the place"
            picked={place}
            onPick={pick}
            className="h-80"
          />
          <p className="mt-3 text-muted" role="status">
            {locating ||
              (place
                ? showPlace(place.latitude, place.longitude)
                : "Click the place on the map. Without a click the position in the photo is used, if your phone saved it.")}
          </p>
        </Card>
      </div>
    </>
  );
}
