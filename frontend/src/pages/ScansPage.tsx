import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Photo } from "../components/Photo";
import { useToast } from "../components/toast";
import {
  Badge,
  Button,
  buttonClass,
  EmptyState,
  PageHeader,
  QueryState,
} from "../components/ui";
import { api, type Page } from "../lib/api";
import { formatDateTime } from "../lib/format";
import { levels, type Scan } from "../lib/roads";

export function ScansPage() {
  const queries = useQueryClient();
  const toast = useToast();
  const [page, setPage] = useState(1);
  const scans = useQuery({
    queryKey: ["scans", "list", page],
    queryFn: () => api.get<Page<Scan>>(`/scans?page=${page}&page_size=12`),
  });
  const remove = useMutation({
    mutationFn: (id: string) => api.delete(`/scans/${id}`),
    onSuccess: () => {
      void queries.invalidateQueries();
      toast.success("Photo deleted");
    },
    onError: toast.error,
  });
  return (
    <>
      <PageHeader
        title="My photos"
        subtitle="Only you and the road office can see them."
      >
        <Link to="/app/check" className={buttonClass()}>
          Check a road
        </Link>
      </PageHeader>
      <QueryState query={scans}>
        {({ items, total, page_size }) =>
          total === 0 ? (
            <EmptyState title="No photos yet">
              Take a photo of a road and let the network look for damage.
            </EmptyState>
          ) : (
            <>
              <ul className="grid gap-x-5 gap-y-7 sm:grid-cols-2 xl:grid-cols-3">
                {items.map((scan) => (
                  <li key={scan.id}>
                    <Link to={`/app/scans/${scan.id}`}>
                      <Photo
                        path={`/scans/${scan.id}/overlay`}
                        alt={`Road photo, score ${scan.score}`}
                        className="rounded-card"
                      />
                    </Link>
                    <div className="mt-2.5 flex items-center gap-3">
                      <b className="text-xl tabular-nums">{scan.score}</b>
                      <Badge tone={levels[scan.level].tone}>
                        {scan.after_repair
                          ? "After repair"
                          : levels[scan.level].label}
                      </Badge>
                      <span className="text-sm text-muted">
                        {formatDateTime(scan.created_at)}
                      </span>
                      <Button
                        small
                        variant="ghost"
                        className="ml-auto"
                        disabled={remove.isPending}
                        onClick={() =>
                          confirm("Delete this photo?") &&
                          remove.mutate(scan.id)
                        }
                      >
                        Delete
                      </Button>
                    </div>
                  </li>
                ))}
              </ul>
              {total > page_size && (
                <div className="mt-8 flex items-center justify-center gap-4">
                  <Button
                    variant="secondary"
                    disabled={page === 1}
                    onClick={() => setPage(page - 1)}
                  >
                    Newer
                  </Button>
                  <Button
                    variant="secondary"
                    disabled={page * page_size >= total}
                    onClick={() => setPage(page + 1)}
                  >
                    Older
                  </Button>
                </div>
              )}
            </>
          )
        }
      </QueryState>
    </>
  );
}
