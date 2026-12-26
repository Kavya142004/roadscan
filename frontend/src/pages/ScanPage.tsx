import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { ScanPhoto } from "../components/Photo";
import { ScanFacts } from "../components/ScanFacts";
import { buttonClass, Card, PageHeader, QueryState } from "../components/ui";
import { api } from "../lib/api";
import { formatDateTime } from "../lib/format";
import { place, type Scan } from "../lib/roads";

function nextStep(scan: Scan) {
  if (scan.hazard_id) return "This place is on the hazard map now.";
  if (scan.level === "good")
    return "No serious damage found, so nothing was reported.";
  return "The photo has no place, so it was not reported. Check it again and click the place on the map.";
}

export function ScanPage() {
  const { id } = useParams();
  const scan = useQuery({
    queryKey: ["scans", id],
    queryFn: () => api.get<Scan>(`/scans/${id}`),
  });
  return (
    <QueryState query={scan}>
      {(s) => (
        <>
          <PageHeader
            title="What the network sees"
            subtitle={`${formatDateTime(s.created_at)}${s.latitude !== null ? `, ${place(s.latitude, s.longitude!)}` : ""}`}
          />
          <div className="grid gap-5 lg:grid-cols-[1.7fr_1fr] *:min-w-0">
            <ScanPhoto scan={s} />
            <Card>
              <ScanFacts scan={s} />
              <p className="mt-5">{nextStep(s)}</p>
              <div className="mt-5 flex flex-wrap gap-2">
                {s.hazard_id && (
                  <Link
                    to={`/app/hazards/${s.hazard_id}`}
                    className={buttonClass()}
                  >
                    Open the hazard
                  </Link>
                )}
                <Link to="/app/check" className={buttonClass("secondary")}>
                  Check another photo
                </Link>
              </div>
            </Card>
          </div>
        </>
      )}
    </QueryState>
  );
}
