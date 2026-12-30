import { afterEach, expect, it, vi } from "vitest";
import { matches, readCamera, yolo } from "@/features/monitoring/read";

const timestamp = "2026-12-28T10:00:00.123456Z";
const snapshot = {
  camera_id: "A", id: 4, timestamp, pipeline_version: "mock-v1", is_stale: false,
  states: {}, occupied_count: 0, unknown_count: 0, known_count: 0, occupancy_ratio: null, source: "last_saved",
} as const;
const status = { ...snapshot, observation_at: timestamp, last_frame_at: timestamp,
  worker_status: "RUNNING", camera_status: "ONLINE", last_heartbeat: timestamp, heartbeat_stale: false };
const frame = { snapshotId: 4, timestamp, pipelineVersion: "mock-v1", synthetic: true, blob: new Blob() };

afterEach(() => vi.unstubAllGlobals());
it("matches instants across offsets and checks the synthetic flag", () => {
  expect(matches(snapshot, { ...frame, timestamp: "2026-12-28T11:00:00.123456+01:00" })).toBe(true);
  expect(matches({ ...snapshot, pipeline_version: yolo }, { ...frame, pipelineVersion: yolo, synthetic: false })).toBe(true);
});
it.each([{ snapshotId: 5 }, { timestamp: timestamp.replace("456", "457") },
  { pipelineVersion: "other" }, { synthetic: false }])("rejects mismatch %j", patch => {
  expect(matches(snapshot, { ...frame, ...patch })).toBe(false);
});

function arrange(code: number, worker = status) {
  const fetch = vi.fn(async (url: string) => {
    if (url.endsWith("/status")) return Response.json(worker);
    if (url.endsWith("/occupancy")) return Response.json(snapshot);
    return new Response(null, { status: code });
  });
  vi.stubGlobal("fetch", fetch);
  return fetch;
}
it.each([204, 409, 503])("hides HTTP %i and bounds retries", async code => {
  const fetch = arrange(code);
  const data = await readCamera("A", new AbortController().signal);
  expect(data.frame).toBeUndefined();
  expect(data.reason).toBeTruthy();
  expect(fetch).toHaveBeenCalledTimes(code === 409 ? 6 : 3);
});
it("propagates a camera 404", async () => {
  arrange(404);
  await expect(readCamera("A", new AbortController().signal)).rejects.toMatchObject({ status: 404 });
});
it("skips the JPEG for expired supervision", async () => {
  const fetch = arrange(200, { ...status, heartbeat_stale: true });
  expect((await readCamera("A", new AbortController().signal)).frame).toBeUndefined();
  expect(fetch).toHaveBeenCalledTimes(2);
});
it("does not start cancelled reads", async () => {
  const fetch = arrange(200);
  await expect(readCamera("A", AbortSignal.abort())).rejects.toMatchObject({ name: "AbortError" });
  expect(fetch).not.toHaveBeenCalled();
});

it.each(["phone","ip","replay"])("requires real JPEGs for %s", kind => {
  for (const n of [1,2,3]) {
    const pipelineVersion = "yolov8s-iou-v1-"+kind+"-t"+n;
    const saved = {...snapshot, pipeline_version:pipelineVersion};
    expect(matches(saved,{...frame,pipelineVersion,synthetic:false})).toBe(true);
    expect(matches(saved,{...frame,pipelineVersion,synthetic:true})).toBe(false);
  }
});
