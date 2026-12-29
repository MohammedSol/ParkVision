import type { components } from "@/generated/openapi";
import { ApiError } from "@/lib/api/client";

export type Job = components["schemas"]["Status"];
export type Result = components["schemas"]["VideoResults"];
export type Preview = components["schemas"]["Preview"];

export function observationAt(rows: Result["observations"], seconds: number) {
  let low = 0, high = rows.length;
  while (low + 1 < high) {
    const middle = Math.floor((low + high) / 2);
    if (rows[middle].time <= seconds) low = middle;
    else high = middle;
  }
  return rows[low];
}

export function csv({observations:rows,stabilization_mode,confirmation_frames}: Pick<Result,"observations"|"stabilization_mode"|"confirmation_frames">) {
  return ["source_frame,time_seconds,free,occupied,unknown,occupancy_ratio,vehicles,inference_ms,stabilization_mode,confirmation_frames",
    ...rows.map(r => [r.frame,r.time,r.free,r.occupied,r.unknown,r.ratio,r.vehicles,r.inference_ms,stabilization_mode,confirmation_frames].join(","))
  ].join("\r\n");
}

export function failure(error: unknown) {
  if (error instanceof ApiError) {
    if (error.status === 404) return "Upload or job expired. Upload the video again.";
    if (error.status === 413) return "Recording exceeds the server size limit.";
    if (error.status === 503) return "Video analysis is disabled or unavailable.";
    if (typeof error.detail === "string") return error.detail;
    if (error.status === 422) return "Check your video and parking regions.";
  }
  return "Video API unavailable. Check your connection and retry.";
}
