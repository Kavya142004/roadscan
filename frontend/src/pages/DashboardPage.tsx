import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import {
  buttonClass,
  Card,
  EmptyState,
  PageHeader,
  QueryState,
  Stat,
} from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import {
  describe,
  levels,
  place,
  type Hazard,
  type Status,
} from "../lib/roads";

type Totals = {
  states: Partial<Record<Status, number>>;
  urgent: number;
  early_warnings: number;
  my_photos: number;
};

function HazardList({ hazards, empty }: { hazards: Hazard[]; empty: string }) {
  if (hazards.length === 0) return <EmptyState title={empty} />;
  return (
    <ul className="-my-2 divide-y divide-line">
      {hazards.map((hazard) => (
        <li key={hazard.id}>
          <Link
            to={`/app/hazards/${hazard.id}`}
            className="flex items-center gap-4 py-3 hover:underline"
          >
            <span
              className="size-3.5 shrink-0 rounded-full"
              style={{ background: levels[hazard.level].color }}
            />
            <span className="min-w-0">
              <b className="block">{describe(hazard)}</b>
              <span className="text-sm text-muted">
                {place(hazard.latitude, hazard.longitude)}
              </span>
            </span>
            <span className="ml-auto text-right">
              <b className="block tabular-nums">{hazard.score}</b>
              <span className="text-sm text-muted">score</span>
            </span>
          </Link>
        </li>
      ))}
    </ul>
  );
}

export function DashboardPage() {
  const { user } = useAuth();
  const totals = useQuery({
    queryKey: ["dashboard"],
    queryFn: () => api.get<Totals>("/dashboard"),
  });
  const hazards = useQuery({
    queryKey: ["hazards", "open"],
    queryFn: () => api.get<Hazard[]>("/hazards?status=open"),
  });
  return (
    <>
      <PageHeader title={`Hello, ${user?.full_name.split(" ")[0]}`}>
        <Link to="/app/hazards" className={buttonClass("secondary")}>
          Open the map
        </Link>
        <Link to="/app/check" className={buttonClass()}>
          Check a road
        </Link>
      </PageHeader>
      <QueryState query={totals}>
        {(t) => (
          <div className="mb-5 grid grid-cols-2 gap-4 lg:grid-cols-4">
            <Stat label="Open places" value={t.states.open ?? 0} />
            <Stat
              label="Early warnings"
              value={t.early_warnings}
              note="cracks that grow"
            />
            <Stat label="Repair planned" value={t.states.planned ?? 0} />
            <Stat
              label="Repaired"
              value={t.states.repaired ?? 0}
              note="checked with a photo"
            />
          </div>
        )}
      </QueryState>
      <QueryState query={hazards}>
        {(list) => (
          <div className="grid items-start gap-5 lg:grid-cols-2">
            <Card title="Most urgent">
              <HazardList hazards={list.slice(0, 5)} empty="No open places" />
            </Card>
            <Card title="Early warnings">
              <HazardList
                hazards={list
                  .filter((h) => h.potholes === 0 && h.growth >= 1)
                  .slice(0, 5)}
                empty="No growing cracks"
              />
            </Card>
          </div>
        )}
      </QueryState>
    </>
  );
}
