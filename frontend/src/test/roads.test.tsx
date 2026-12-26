import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, expect, test, vi } from "vitest";
import { ToastProvider } from "../components/toast";
import { api } from "../lib/api";
import {
  describe as describeHazard,
  type Hazard,
  type Scan,
} from "../lib/roads";
import { ScanPage } from "../pages/ScanPage";
import { ScansPage } from "../pages/ScansPage";

const hazard: Hazard = {
  id: "h1",
  latitude: 21.14,
  longitude: 79.08,
  status: "open",
  score: 62,
  potholes: 2,
  growth: 0,
  priority: 45,
  level: "high",
  days_until_dangerous: null,
  created_at: "2026-12-01T10:00:00Z",
};
const scan: Scan = {
  id: "s1",
  hazard_id: "h1",
  after_repair: false,
  latitude: 21.14,
  longitude: 79.08,
  pothole_share: 0.032,
  crack_share: 0.05,
  potholes: 2,
  score: 62,
  level: "high",
  created_at: "2026-12-01T10:00:00Z",
};

beforeEach(() => {
  vi.restoreAllMocks();
  URL.createObjectURL = vi.fn(() => "blob:photo");
  URL.revokeObjectURL = vi.fn();
  vi.spyOn(api, "blob").mockResolvedValue(new Blob());
});

function show(page: "scan" | "scans") {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ToastProvider>
        <MemoryRouter
          initialEntries={[page === "scan" ? "/scan/s1" : "/scans"]}
        >
          <Routes>
            <Route path="/scan/:id" element={<ScanPage />} />
            <Route path="/scans" element={<ScansPage />} />
          </Routes>
        </MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  );
}

test("describes a hazard in a few words", () => {
  expect(describeHazard(hazard)).toBe("2 potholes");
  expect(describeHazard({ ...hazard, potholes: 1 })).toBe("1 pothole");
  expect(describeHazard({ ...hazard, potholes: 0 })).toBe("Only cracks");
  expect(describeHazard({ ...hazard, days_until_dangerous: 40 })).toBe(
    "Dangerous in about 40 days",
  );
  expect(describeHazard({ ...hazard, status: "repaired" })).toBe("Repaired");
});

test("shows the score and switches between photo and marks", async () => {
  vi.spyOn(api, "get").mockResolvedValue(scan);
  show("scan");
  expect(await screen.findByText("62")).toBeVisible();
  expect(screen.getByText("3.2%")).toBeVisible();
  expect(screen.getByRole("link", { name: "Open the hazard" })).toHaveAttribute(
    "href",
    "/app/hazards/h1",
  );
  expect(await screen.findByAltText("Photo with marked damage")).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: "Hide the marks" }));
  expect(await screen.findByAltText("Photo of the road")).toBeVisible();
  expect(api.blob).toHaveBeenLastCalledWith("/scans/s1/photo");
});

test("explains why a photo without a place is not reported", async () => {
  vi.spyOn(api, "get").mockResolvedValue({
    ...scan,
    hazard_id: null,
    latitude: null,
    longitude: null,
  });
  show("scan");
  expect(await screen.findByText(/photo has no place/)).toBeVisible();
  expect(screen.queryByText("Open the hazard")).not.toBeInTheDocument();
});

test("deletes a photo only after a question", async () => {
  const page = { items: [scan], total: 1, page: 1, page_size: 12 };
  vi.spyOn(api, "get").mockResolvedValue(page);
  const remove = vi.spyOn(api, "delete").mockResolvedValue(undefined);
  const question = vi.spyOn(window, "confirm").mockReturnValue(false);
  show("scans");
  const button = await screen.findByRole("button", { name: "Delete" });
  fireEvent.click(button);
  expect(remove).not.toHaveBeenCalled();
  question.mockReturnValue(true);
  fireEvent.click(button);
  await waitFor(() => expect(remove).toHaveBeenCalledWith("/scans/s1"));
});
