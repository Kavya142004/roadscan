import { useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { useCallback, useState } from "react";
import { Link } from "react-router-dom";
import { RoadMap } from "../components/RoadMap";
import { useToast } from "../components/toast";
import {
  Button,
  buttonClass,
  Card,
  cx,
  EmptyState,
  PageHeader,
  QueryState,
  Select,
} from "../components/ui";
import { api, downloadFile } from "../lib/api";
import { useAuth } from "../lib/auth";
import {
  describe,
  levels,
  place,
  statusLabels,
  type Hazard,
} from "../lib/roads";

/** Early warnings are cracks without a pothole that become worse. */
type Filter = "open" | "early" | "planned" | "repaired";
const filters: { value: Filter; label: string }[] = [
  { value: "open", label: "Open" },
  { value: "early", label: "Early warnings" },
  { value: "planned", label: "Repair planned" },
  { value: "repaired", label: "Repaired" },
];

export function HazardsPage() {
  const { user } = useAuth();
  const toast = useToast();
  const [filter, setFilter] = useState<Filter>("open");
  const [selected, setSelected] = useState<string | null>(null);
  const select = useCallback((id: string) => setSelected(id), []);
  const status = filter === "early" ? "open" : filter;
  const hazards = useQuery({
    queryKey: ["hazards", status],
    queryFn: () => api.get<Hazard[]>(`/hazards?status=${status}`),
    select: useCallback(
      (list: Hazard[]) =>
        filter === "early"
          ? list.filter((h) => h.potholes === 0 && h.growth >= 1)
          : list,
      [filter],
    ),
  });
  const chosen = hazards.data?.find((h) => h.id === selected);

  return (
    <>
      <PageHeader
        title="Hazard map"
        subtitle="Red places are dangerous now. Early warnings are cracks that grow and can become potholes."
      >
        <Select
          label="Show"
          options={filters}
          value={filter}
          onChange={(event) => {
            setFilter(event.target.value as Filter);
            setSelected(null);
          }}
        />
        {user?.role !== "citizen" && (
          <Button
            variant="secondary"
            className="self-end"
            onClick={() =>
              void downloadFile(
                "/hazards/report.csv",
                "roadscan-work-list.csv",
              ).catch(toast.error)
            }
          >
            <Download className="size-4" aria-hidden /> Work list
          </Button>
        )}
      </PageHeader>
      <div className="grid gap-5 xl:grid-cols-[1.9fr_1fr] *:min-w-0">
        <div>
          <RoadMap
            label="Map of the damaged places"
            hazards={hazards.data}
            selected={selected}
            onSelect={select}
            className="h-[26rem] xl:h-[calc(100dvh-15rem)] xl:min-h-[30rem]"
          />
          <p className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-sm">
            {(["high", "medium", "low"] as const).map((level) => (
              <span key={level} className="flex items-center gap-2">
                <span
                  className="size-3 rounded-full"
                  style={{ background: levels[level].color }}
                />
                {levels[level].label}
              </span>
            ))}
          </p>
        </div>
        <Card title="Most urgent first">
          <QueryState query={hazards}>
            {(list) =>
              list.length === 0 ? (
                <EmptyState title="Nothing here">
                  No place has this status.
                </EmptyState>
              ) : (
                <ol className="-mx-2 max-h-[30rem] xl:max-h-[max(26rem,calc(100dvh-19rem))] overflow-y-auto">
                  {list.map((hazard) => (
                    <li key={hazard.id}>
                      <button
                        type="button"
                        aria-pressed={hazard.id === selected}
                        onClick={() => setSelected(hazard.id)}
                        className={cx(
                          "flex w-full cursor-pointer items-center gap-4 rounded-control px-2 py-2.5 text-left hover:bg-hover",
                          hazard.id === selected && "bg-accent-soft",
                        )}
                      >
                        <b className="w-9 text-right text-xl tabular-nums">
                          {hazard.priority}
                        </b>
                        <span
                          className="size-3 shrink-0 rounded-full"
                          style={{ background: levels[hazard.level].color }}
                        />
                        <span className="min-w-0">
                          <span className="block font-semibold">
                            {describe(hazard)}
                          </span>
                          <span className="block text-sm text-muted">
                            {place(hazard.latitude, hazard.longitude)}
                          </span>
                        </span>
                      </button>
                    </li>
                  ))}
                </ol>
              )
            }
          </QueryState>
          {chosen && (
            <div className="mt-4 flex items-center justify-between gap-3 border-t border-line pt-4">
              <span>{statusLabels[chosen.status]}</span>
              <Link to={`/app/hazards/${chosen.id}`} className={buttonClass()}>
                Open this place
              </Link>
            </div>
          )}
        </Card>
      </div>
    </>
  );
}
