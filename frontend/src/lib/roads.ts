import type { Tone } from "../components/ui";

export type Level = "good" | "low" | "medium" | "high";
export type Status = "open" | "planned" | "repaired";

export type Scan = {
  id: string;
  hazard_id: string | null;
  after_repair: boolean;
  latitude: number | null;
  longitude: number | null;
  pothole_share: number;
  crack_share: number;
  potholes: number;
  score: number;
  level: Level;
  created_at: string;
};

export type Hazard = {
  id: string;
  latitude: number;
  longitude: number;
  status: Status;
  score: number;
  potholes: number;
  growth: number;
  priority: number;
  level: Level;
  days_until_dangerous: number | null;
  created_at: string;
};

export type HazardDetail = Hazard & {
  scans: Scan[];
  events: { id: string; text: string; created_at: string }[];
};

export const levels: Record<
  Level,
  { label: string; tone: Tone; color: string }
> = {
  good: { label: "Good road", tone: "success", color: "#2f9e58" },
  low: { label: "Early damage", tone: "warning", color: "#e8b100" },
  medium: { label: "Damaged", tone: "serious", color: "#f07818" },
  high: { label: "Dangerous", tone: "danger", color: "#d92d20" },
};

export const statusLabels: Record<Status, string> = {
  open: "Open",
  planned: "Repair planned",
  repaired: "Repaired",
};

export const percent = (value: number, digits = 1) =>
  `${(value * 100).toFixed(digits)}%`;

export const place = (latitude: number, longitude: number) =>
  `${latitude.toFixed(4)}, ${longitude.toFixed(4)}`;

/** The same limits as in backend/app/services/hazards.py */
export const levelOf = (score: number): Level =>
  score < 8 ? "good" : score < 25 ? "low" : score < 50 ? "medium" : "high";

/** What a person should know about this place, in a few words. */
export function describe(hazard: Hazard) {
  if (hazard.status === "repaired") return "Repaired";
  if (hazard.days_until_dangerous !== null)
    return `Dangerous in about ${hazard.days_until_dangerous} days`;
  if (hazard.potholes === 0) return "Only cracks";
  return hazard.potholes === 1 ? "1 pothole" : `${hazard.potholes} potholes`;
}
