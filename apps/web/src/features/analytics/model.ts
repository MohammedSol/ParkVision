import type { components } from "@/generated/openapi";
import { yolo } from "../monitoring/read";
import { source } from "../overview/model";

export type Analytics = components["schemas"]["AnalyticsResponse"];
export type Period = Analytics["periods"][number];
export type Filters = { camera: string; start: string; end: string; granularity: "hour" | "day" };
export const hour = 3600000;
export const pageSize = 10;

export function preset(days: number, now = Date.now()) {
  const minute = (ms: number) => new Date(ms).toISOString().slice(0, 16);
  return { start: minute(now - days * 24 * hour), end: minute(now) };
}

export function validRange({ start, end }: Pick<Filters, "start" | "end">) {
  return [start, end].every(value => {
    const ms = Date.parse(value + "Z");
    return Number.isFinite(ms) && new Date(ms).toISOString().slice(0, 16) === value;
  }) && start < end;
}

export function provenance(version: string) {
  if (version === yolo) return "Non-synthetic · YOLO";
  if (version === "fixture-v1") return "Synthetic fixture";
  return source(version);
}

export function chartRows(data: Analytics) {
  const step = data.granularity === "hour" ? hour : 24 * hour;
  const rows: { time: number; mean: number | null; period?: Period; fill?: string }[] = [];
  for (const period of data.periods) {
    const time = Date.parse(period.bucket_start);
    const prev = rows.at(-1);
    // A single null breaks the line, even across a multi-year gap.
    if (prev && time > prev.time + step) rows.push({ time: prev.time + step, mean: null });
    rows.push({ time, mean: period.average_occupancy, period,
      fill: period.high_occupancy ? "var(--occupied)" : "var(--cyan)" });
  }
  return rows;
}

export function extremes(periods: Period[]) {
  const valid = periods.filter(p => p.average_occupancy != null);
  const ordered = valid.sort((a,b) => a.average_occupancy! - b.average_occupancy!);
  return { low: ordered[0], high: ordered.at(-1) };
}
