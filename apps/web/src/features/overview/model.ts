import type { components } from "@/generated/openapi";

type Schema = components["schemas"];
export type Overview = Schema["OverviewResponse"];
export type Camera = Schema["CameraSummary"];
export type Status = Schema["WorkerResponse"];
export type StatusMap = Map<string, Status>;

const percent = new Intl.NumberFormat("en-US", { style: "percent", maximumFractionDigits: 2 });
export const rate = (value: number | null) => value == null ? "—" : percent.format(value);
export const utc = (date: string | number) =>
  new Date(date).toISOString().replace("T", " ").slice(0, 19) + " UTC";

export function managed(version:string|null) {
  return /^yolov8s-iou-v1-(replay|phone|ip)-t[123]$/.test(version ?? "");
}

export function source(version: string | null) {
  if (version === "synthetic-v1") return "Synthetic seed";
  if (version === "mock-v1") return "Synthetic mock";
  if (managed(version)) {
    if (version?.includes("-phone-")) return "Live Smartphone Stream";
    if (version?.includes("-ip-")) return "Live IP Camera";
    return "Recorded Video Replay";
  }
  return "Not reported";
}

export function connection(status?: Status) {
  if (!status?.camera_status) return null;
  if (status.camera_status === "ONLINE" && status.heartbeat_stale !== false) return null;
  return status.camera_status;
}

export function online(cameras: Camera[], statuses?: StatusMap) {
  const states = cameras.map(camera => connection(statuses?.get(camera.camera_id)));
  const confirmed = states.filter(state => state === "ONLINE").length;
  const unknown = states.filter(state => state === null).length;
  return { value: unknown ? null : confirmed, confirmed, unknown };
}

export const categories = [
  { key: "free", name: "Free", color: "var(--free)" },
  { key: "occupied", name: "Occupied", color: "var(--occupied)" },
  { key: "unknown", name: "Unknown", color: "var(--unknown)" },
  { key: "unobserved", name: "Unobserved", color: "var(--unobserved)" },
] as const;
