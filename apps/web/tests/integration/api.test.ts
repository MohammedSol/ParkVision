import { createServer } from "node:http";
import { once } from "node:events";
import { afterAll, beforeAll, expect, it, vi } from "vitest";
import { GET, HEAD } from "@/app/api/parkvision/[[...path]]/route";
import { get } from "@/lib/api/client";
import { prefix } from "@/lib/api/endpoints";

const nativeFetch = globalThis.fetch;
const occupancy = "/api/v1/cameras/{id}/occupancy";
const frame = "/api/v1/cameras/{id}/frame";
const jpeg = Buffer.from([255, 216, 255, 217]);
let hits = 0;
const server = createServer((req, res) => {
  hits++;
  const [, , , , id, resource] = req.url!.split("/");
  if (id === "hang") return;
  if (id === "html") return res.writeHead(500, { "Content-Type": "text/html" }).end("<html>");
  if (id === "redirect") {
    res.writeHead(302, { location: "/health" }).end();
    return;
  }
  if (id === "204") return res.writeHead(204).end();
  if (resource === "frame" && !Number(id)) {
    res.writeHead(200, {
      "Content-Type": "image/jpeg", "X-Snapshot-Id": id === "bad" ? "?" : "12",
      "X-Frame-Timestamp": "2026-01-01T10:00:00Z", "X-Pipeline-Version": "mock-v1",
      "X-Frame-Synthetic": "false", "Set-Cookie": "private=1",
    }).end(jpeg);
    return;
  }
  res.writeHead(Number(id) || 200, { "Content-Type": "application/json" });
  res.end(JSON.stringify({ detail: id === "422" ? [{ msg: "invalid" }] : "failure",
    path: req.url, cookie: req.headers.cookie, auth: req.headers.authorization }));
});

beforeAll(async () => {
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  const address = server.address();
  if (!address || typeof address === "string") throw Error("No TCP port");
  vi.stubEnv("PARKVISION_API_URL", "http://127.0.0.1:" + address.port);
  // Only bridge browser-relative requests. The handler uses real TCP.
  vi.stubGlobal("fetch", (url: URL | string, init: RequestInit) =>
    typeof url === "string" && url.startsWith(prefix)
      ? GET(new Request("http://web" + url, init))
      : nativeFetch(url, init));
});
afterAll(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
  server.close();
  server.closeAllConnections();
});

it("encodes camera and typed filters, retaining zero", async () => {
  const result = await get("/api/v1/cameras/{id}/analytics", {
    id: "A B", query: { high_threshold: 0, granularity: "day", start: null },
  });
  expect(result).toMatchObject({ path: "/api/v1/cameras/A%20B/analytics?high_threshold=0&granularity=day" });
});
it.each([404, 409, 422, 500, 503])("keeps HTTP %i and detail", async status => {
  await expect(get(frame, { id: String(status) })).rejects.toMatchObject({
    status, detail: status === 422 ? [{ msg: "invalid" }] : "failure",
  });
});
it("handles both empty responses", async () => {
  expect(await get(frame, { id: "204" })).toBeNull();
  expect(await get(occupancy, { id: "204" })).toBeNull();
});
it("preserves JPEG bytes and metadata", async () => {
  const image = await get(frame, { id: "ok" });
  expect(image).toMatchObject({ snapshotId: 12, pipelineVersion: "mock-v1",
    timestamp: "2026-01-01T10:00:00Z", synthetic: false });
  expect(image?.blob.type).toBe("image/jpeg");
  expect(Buffer.from(await image!.blob.arrayBuffer())).toEqual(jpeg);
});
it("rejects incomplete metadata", async () => {
  await expect(get(frame, { id: "bad" })).rejects.toThrow("Invalid frame metadata");
});
const request = (path: string, init?: RequestInit) => new Request("http://web" + prefix + path, init);
it("drops credentials and cookies in both directions", async () => {
  const result = await GET(request("/health", { headers: { Cookie: "x=y", Authorization: "secret" } }));
  expect(await result.json()).toEqual({ detail: "failure", path: "/health" });
  const image = await GET(request("/api/v1/cameras/a/frame"));
  expect(image.headers.has("set-cookie")).toBe(false);
  expect(image.headers.get("cache-control")).toContain("no-store");
});
it("blocks unsupported methods and routes before fetch", async () => {
  const before = hits;
  expect(HEAD().status).toBe(405);
  expect((await GET(request("/health", { method: "POST" }))).status).toBe(405);
  expect((await GET(request("/admin"))).status).toBe(404);
  expect(hits).toBe(before);
});
it("does not follow redirects", async () => {
  const before = hits;
  await expect(get(occupancy, { id: "redirect" })).rejects.toMatchObject({ status: 502 });
  expect(hits).toBe(before + 1);
});
it("keeps error status without serving HTML on the app origin", async () => {
  const response = await GET(request("/api/v1/cameras/html/status"));
  expect(response.status).toBe(500);
  expect(response.headers.get("content-type")).toBe("application/octet-stream");
});
it("cancels an in-flight upstream request", async () => {
  const controller = new AbortController();
  const result = GET(request("/api/v1/cameras/hang/status", { signal: controller.signal }));
  controller.abort();
  expect((await result).status).toBe(499);
});
it("reports upstream timeout", async () => {
  const timeout = AbortSignal.timeout(15);
  const spy = vi.spyOn(AbortSignal, "timeout").mockReturnValue(timeout);
  try {
    expect((await GET(request("/api/v1/cameras/hang/status"))).status).toBe(504);
  } finally { spy.mockRestore(); }
});
it("preserves browser abort and timeout reasons", async () => {
  await expect(get("/health", { signal: AbortSignal.abort() })).rejects.toMatchObject({ name: "AbortError" });
  const spy = vi.spyOn(globalThis, "fetch").mockImplementationOnce((_, init) =>
    new Promise((_, reject) => init!.signal!.addEventListener("abort", () => reject(init!.signal!.reason))));
  try {
    await expect(get("/health", { timeoutMs: 10 })).rejects.toMatchObject({ name: "TimeoutError" });
  } finally { spy.mockRestore(); }
});
