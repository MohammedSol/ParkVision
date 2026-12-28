import { resolveTarget } from "@/lib/api/endpoints";

const forwarded = [
  "content-type", "x-snapshot-id", "x-frame-timestamp",
  "x-pipeline-version", "x-frame-synthetic",
];

function failure(status: number, detail: string) {
  return Response.json({ detail }, { status, headers: { "Cache-Control": "no-store" } });
}

// Next would otherwise implement HEAD by invoking GET.
export function HEAD() {
  return new Response(null, { status: 405, headers: { Allow: "GET" } });
}

export async function GET(request: Request) {
  if (request.method !== "GET") return HEAD();
  const timeout = AbortSignal.timeout(8000);
  try {
    const target = resolveTarget(new URL(request.url),
      process.env.PARKVISION_API_URL ?? "http://127.0.0.1:8000");
    if (!target) return failure(404, "Unsupported route or query");
    const response = await fetch(target, {
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.any([request.signal, timeout]),
    });
    const headers = new Headers({
      "Cache-Control": "no-store, max-age=0",
      "X-Content-Type-Options": "nosniff",
    });
    for (const name of forwarded) {
      const value = response.headers.get(name);
      if (value !== null) headers.set(name, value);
    }
    // Never serve upstream error pages as executable HTML on the app origin.
    const mime = headers.get("content-type")?.split(";")[0].trim().toLowerCase();
    if (response.status !== 204 && mime !== "application/json" && mime !== "image/jpeg") {
      headers.set("Content-Type", "application/octet-stream");
    }
    // Finish reading inside the timeout, including the JPEG (up to 4 MiB).
    const body = response.status === 204 ? null : await response.arrayBuffer();
    return new Response(body, { status: response.status, headers });
  } catch {
    if (request.signal.aborted) return failure(499, "Request cancelled");
    return timeout.aborted ? failure(504, "Upstream timeout") : failure(502, "Upstream unavailable");
  }
}
