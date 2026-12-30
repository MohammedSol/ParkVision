import type { components } from "@/generated/openapi";
import { ApiError, get, type Frame } from "@/lib/api/client";
import { managed, type Status } from "../overview/model";

type Snapshot = components["schemas"]["LatestResponse"];
export const yolo = "yolov8s-iou-v1-temporal3";

function instant(value: string) {
  // Date.parse alone drops Python's sub-millisecond digits.
  const fraction = value.match(/\.(\d+)/)?.[1] ?? "";
  return Date.parse(value) + ":" + fraction.slice(3).replace(/0+$/, "");
}

export function matches(snapshot: Snapshot, frame: Frame) {
  return frame.snapshotId === snapshot.id &&
    instant(frame.timestamp) === instant(snapshot.timestamp) &&
    frame.pipelineVersion === snapshot.pipeline_version &&
    frame.synthetic === (snapshot.pipeline_version !== yolo && !managed(snapshot.pipeline_version));
}

export function message(error: unknown) {
  if (error instanceof ApiError) {
    switch (error.status) {
      case 404: return "Camera not found";
      case 409: return "Frame is stale or out of sync";
      case 503: return "Service unavailable";
      case 504: return "Request timed out";
      case 200: return "Invalid image or metadata";
      default: return "Request failed · HTTP " + error.status;
    }
  }
  return error instanceof Error && error.name === "TimeoutError" ? "Request timed out" : "Network or response error";
}

export type Reading = {
  status: Status;
  snapshot: Snapshot | null;
  frame?: Frame;
  reason?: string;
};

export async function readCamera(id: string, signal: AbortSignal): Promise<Reading> {
  const options = { id, signal, timeoutMs: 4000 };
  for (let attempt = 0; ; attempt++) {
    signal.throwIfAborted();
    const status = await get("/api/v1/cameras/{id}/status", options);
    const snapshot = await get("/api/v1/cameras/{id}/occupancy", options);
    if (status.camera_id !== id || (snapshot && snapshot.camera_id !== id)) {
      throw new ApiError(409, "Wrong camera");
    }
    const pair = { status, snapshot };
    if (!snapshot) return { ...pair, reason: "No observations" };
    if (status.worker_status !== "RUNNING" || status.camera_status !== "ONLINE" ||
        status.heartbeat_stale !== false || status.is_stale !== false || snapshot.is_stale !== false ||
        status.last_error || !status.last_heartbeat) {
      return { ...pair, reason: "No verified recent image" };
    }
    if (status.observation_at && status.last_frame_at &&
        instant(status.observation_at) === instant(snapshot.timestamp) &&
        instant(status.last_frame_at) === instant(snapshot.timestamp) &&
        status.pipeline_version === snapshot.pipeline_version) {
      try {
        const frame = await get("/api/v1/cameras/{id}/frame", options);
        if (!frame) return { ...pair, reason: "No image available" };
        if (matches(snapshot, frame)) return { ...pair, frame };
      } catch (error) {
        signal.throwIfAborted();
        if (!(error instanceof ApiError) || error.status !== 409) {
          if (error instanceof ApiError && error.status === 404) throw error;
          return { ...pair, reason: message(error) };
        }
      }
    }
    if (attempt) return { ...pair, reason: "Frame is stale or out of sync" };
  }
}
