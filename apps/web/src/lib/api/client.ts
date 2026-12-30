import type { paths, components } from "@/generated/openapi";
import { analysisPath, videoPath, cameraSegment, prefix, type GetPath } from "./endpoints";

type Params<P extends GetPath> = paths[P]["get"]["parameters"];
type Options = { signal?: AbortSignal; timeoutMs?: number };
type Args<P extends GetPath> = Params<P> extends { path: { id: string } }
  ? [options: Options & { id: string; query?: Params<P>["query"] }]
  : [options?: Options];

export type Frame = {
  blob: Blob;
  snapshotId: number;
  timestamp: string;
  pipelineVersion: string;
  synthetic: boolean;
};

type Responses<P extends GetPath> = paths[P]["get"]["responses"];
type Result<P extends GetPath> =
  (Responses<P>[200]["content"] extends { "application/json": infer T } ? T : Frame)
  | (204 extends keyof Responses<P> ? null : never);

export class ApiError extends Error {
  constructor(public readonly status: number, public readonly detail: unknown,
    public readonly visionOwner?: string | null) {
    super(typeof detail === "string" ? detail : `HTTP ${status}`);
  }
}

async function frame(response: Response): Promise<Frame> {
  const h = response.headers;
  const snapshotId = Number(h.get("x-snapshot-id"));
  const timestamp = h.get("x-frame-timestamp");
  const pipelineVersion = h.get("x-pipeline-version");
  const synthetic = h.get("x-frame-synthetic");
  if (!Number.isSafeInteger(snapshotId) || snapshotId < 1 || !timestamp ||
      !Number.isFinite(Date.parse(timestamp)) || !pipelineVersion ||
      (synthetic !== "true" && synthetic !== "false")) {
    throw new ApiError(response.status, "Invalid frame metadata");
  }
  return { blob: await response.blob(), snapshotId, timestamp, pipelineVersion, synthetic: synthetic === "true" };
}

async function decode(response: Response, path: keyof paths) {
  const type = response.headers.get("content-type")?.split(";")[0].trim().toLowerCase();
  if (!response.ok) {
    const body = await response.text();
    let detail: unknown = response.statusText;
    if (type === "application/json") {
      try { detail = JSON.parse(body)?.detail ?? detail; } catch { /* Keep HTTP status. */ }
    }
    throw new ApiError(response.status, detail, response.headers.get("x-vision-owner"));
  }
  if (response.status === 204 && (path.endsWith("/frame") || path.endsWith("/occupancy"))) return null;
  if (path.endsWith("/frame") && type === "image/jpeg") return frame(response);
  if (!path.endsWith("/frame") && type === "application/json") return response.json();
  throw new ApiError(response.status, "Unexpected response type");
}

export async function get<P extends GetPath>(path: P, ...args: Args<P>): Promise<Result<P>> {
  const options: Options & { id?: string; query?: Params<P>["query"] } = args[0] ?? {};
  const { id } = options;
  const route = id !== undefined ? path.replace("{id}", () => cameraSegment(id)) : path;
  const query = new URLSearchParams();
  if ("query" in options) {
    for (const [key, value] of Object.entries(options.query ?? {})) {
      if (value != null) query.set(key, String(value));
    }
  }
  const timeout = AbortSignal.timeout(options.timeoutMs ?? 10000);
  const signal = options.signal ? AbortSignal.any([options.signal, timeout]) : timeout;
  signal.throwIfAborted();
  const url = prefix + (route === "/" ? "" : route) + (query.size ? "?" + query : "");
  const response = await fetch(url, { cache: "no-store", signal });
  return decode(response, path) as Promise<Result<P>>;
}

export type Analysis = paths[typeof analysisPath]["post"]["responses"][200]["content"]["application/json"];

export async function analyzeImage(image: File, rois: string, signal: AbortSignal): Promise<Analysis> {
  const body = new FormData();
  body.set("image", image);
  body.set("rois", rois);
  const response = await fetch(prefix + analysisPath, {
    method: "POST", body, cache: "no-store", redirect: "error",
    signal: AbortSignal.any([signal, AbortSignal.timeout(125000)]),
  });
  return decode(response, analysisPath);
}

type Schema = components["schemas"];
async function videoCall<T>(suffix: string, options: RequestInit = {}): Promise<T> {
  const timeout = AbortSignal.timeout(suffix === "/preview" ? 185000 : 25000);
  const response = await fetch(prefix + videoPath + suffix, {
    ...options, redirect: "error", cache: "no-store",
    signal: options.signal ? AbortSignal.any([options.signal, timeout]) : timeout,
  });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new ApiError(response.status, data.detail);
  }
  return response.json();
}

export const videoApi = {
  async active(signal: AbortSignal) {
    const response = await fetch(prefix + "/api/v1/sources", {
      cache: "no-store", signal: AbortSignal.any([signal, AbortSignal.timeout(10000)]),
    });
    if (!response.ok) throw new ApiError(response.status, "Cannot access active jobs");
    const {active_video_job: id}: Schema["Inventory"] = await response.json();
    return id ? videoApi.status(id, signal) : null;
  },
  preview(file: File, signal: AbortSignal) {
    const body = new FormData();
    body.set("video", file);
    return videoCall<Schema["Preview"]>("/preview", { method: "POST", body, signal });
  },
  start(data: Schema["VideoRequest"]) {
    return videoCall<Schema["Status"]>("", { method: "POST",
      headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });
  },
  status: (id: string, signal: AbortSignal) => videoCall<Schema["Status"]>("/"+id+"/status", { signal }),
  results: (id: string, signal: AbortSignal) => videoCall<Schema["VideoResults"]>("/"+id+"/results", { signal }),
  cancel: (id: string) => videoCall<Schema["Status"]>("/"+id, { method: "DELETE" }),
  diagnostics: (id: string, frame: number, signal: AbortSignal) =>
    videoCall<Schema["VideoDiagnostics"]>("/"+id+"/diagnostics/"+frame,{signal}),
  download: (id: string) => prefix + videoPath + "/" + id + "/download",
};
