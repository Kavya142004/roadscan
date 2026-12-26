import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ImageUp } from "lucide-react";
import { useState, type ChangeEvent } from "react";
import { useParams } from "react-router-dom";
import { LineChart } from "../components/charts";
import { ScanPhoto } from "../components/Photo";
import { RoadMap } from "../components/RoadMap";
import { ScanFacts } from "../components/ScanFacts";
import { useToast } from "../components/toast";
import {
  Badge,
  Button,
  buttonClass,
  Card,
  cx,
  EmptyState,
  PageHeader,
  QueryState,
} from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { formatDate, formatDateTime } from "../lib/format";
import {
  describe,
  levels,
  place,
  statusLabels,
  type HazardDetail,
  type Status,
} from "../lib/roads";

function RoadOffice({ hazard }: { hazard: HazardDetail }) {
  const queries = useQueryClient();
  const toast = useToast();
  const refresh = () => void queries.invalidateQueries();
  const change = useMutation({
    mutationFn: (status: Status) =>
      api.put(`/hazards/${hazard.id}/status`, { status }),
    onSuccess: refresh,
    onError: toast.error,
  });
  const repair = useMutation({
    mutationFn: (file: Blob) => {
      const form = new FormData();
      form.append("file", file);
      return api.post<{ accepted: boolean }>(
        `/hazards/${hazard.id}/repair`,
        form,
      );
    },
    onSuccess: ({ accepted }) => {
      refresh();
      if (accepted) toast.success("Repair accepted, the place is closed");
      else
        toast.error(new Error("The network still sees damage. Not accepted."));
    },
    onError: toast.error,
  });

  function upload(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (file) repair.mutate(file);
    event.target.value = "";
  }
  if (hazard.status === "repaired") return null;
  return (
    <Card title="Road office">
      <p>
        A place is closed only with a photo of the repaired road on which the
        network finds no damage.
      </p>
      <div className="mt-4 flex flex-wrap gap-2">
        <label
          className={cx(
            buttonClass(),
            "has-focus-visible:outline-3 has-focus-visible:outline-focus",
            repair.isPending && "pointer-events-none opacity-55",
          )}
        >
          <ImageUp className="size-4" aria-hidden />
          {repair.isPending ? "Checking…" : "Upload repair photo"}
          <input
            type="file"
            accept="image/jpeg,image/png,image/webp"
            className="sr-only"
            onChange={upload}
          />
        </label>
        <Button
          variant="secondary"
          disabled={change.isPending}
          onClick={() =>
            change.mutate(hazard.status === "open" ? "planned" : "open")
          }
        >
          {hazard.status === "open" ? "Plan the repair" : "Cancel the plan"}
        </Button>
      </div>
    </Card>
  );
}

function Details({ hazard }: { hazard: HazardDetail }) {
  const { user } = useAuth();
  const [index, setIndex] = useState(0);
  const { scans } = hazard;
  const scan = scans[Math.min(index, scans.length - 1)];
  const history = [...scans].reverse();
  return (
    <>
      <PageHeader
        title={describe(hazard)}
        subtitle={`${place(hazard.latitude, hazard.longitude)}, reported on ${formatDate(hazard.created_at)}`}
      >
        <Badge
          tone={
            hazard.status === "repaired" ? "success" : levels[hazard.level].tone
          }
        >
          {statusLabels[hazard.status]}
        </Badge>
        <Badge>Priority {hazard.priority}</Badge>
      </PageHeader>
      <div className="grid gap-5 lg:grid-cols-[1.7fr_1fr] *:min-w-0">
        <div className="space-y-5">
          {scan ? (
            <>
              <ScanPhoto scan={scan} />
              {scans.length > 1 && (
                <div className="flex flex-wrap gap-2">
                  {scans.map((s, i) => (
                    <Button
                      key={s.id}
                      small
                      variant={s.id === scan.id ? "primary" : "secondary"}
                      aria-pressed={s.id === scan.id}
                      onClick={() => setIndex(i)}
                    >
                      {formatDate(s.created_at)}
                      {s.after_repair && ", repair"}
                    </Button>
                  ))}
                </div>
              )}
            </>
          ) : (
            <Card>
              <EmptyState title="Photos are private">
                Only the person who took a photo and the road office can see it.
              </EmptyState>
            </Card>
          )}
          {history.length > 1 && (
            <Card title="Damage score over time">
              <LineChart
                labels={history.map((s) => formatDate(s.created_at))}
                series={[
                  {
                    name: "Damage score",
                    color: "var(--accent)",
                    values: history.map((s) => s.score),
                  },
                ]}
                max={100}
                summary={`From ${history[0].score} to ${history.at(-1)!.score}`}
              />
              {hazard.growth >= 1 && hazard.status === "open" && (
                <p className="mt-3">
                  It becomes worse by {hazard.growth.toFixed(0)} points in 30
                  days
                  {hazard.days_until_dangerous !== null &&
                    `. At this speed it is dangerous in about ${hazard.days_until_dangerous} days`}
                  .
                </p>
              )}
            </Card>
          )}
        </div>
        <div className="space-y-5">
          {scan && (
            <Card>
              <ScanFacts scan={scan} />
            </Card>
          )}
          {user?.role !== "citizen" && <RoadOffice hazard={hazard} />}
          <Card title="History">
            <ol className="space-y-3">
              {hazard.events.map((event) => (
                <li key={event.id} className="flex justify-between gap-4">
                  <span>{event.text}</span>
                  <span className="shrink-0 text-sm text-muted">
                    {formatDateTime(event.created_at)}
                  </span>
                </li>
              ))}
            </ol>
          </Card>
          <RoadMap
            label="Where the place is"
            hazards={[hazard]}
            selected={hazard.id}
            className="h-60"
          />
        </div>
      </div>
    </>
  );
}

export function HazardPage() {
  const { id } = useParams();
  const hazard = useQuery({
    queryKey: ["hazards", id],
    queryFn: () => api.get<HazardDetail>(`/hazards/${id}`),
  });
  return (
    <QueryState query={hazard}>{(h) => <Details hazard={h} />}</QueryState>
  );
}
