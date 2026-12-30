import { analysisPath, prefix, resolveTarget, videoPath } from "@/lib/api/endpoints";

const forwarded = [
  "content-type", "x-snapshot-id", "x-frame-timestamp",
  "x-pipeline-version", "x-frame-synthetic", "x-vision-owner",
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
  if (new URL(request.url).pathname.startsWith(prefix + sourcePath)) return sources(request);
  if (new URL(request.url).pathname.startsWith(prefix + videoPath)) return video(request);
  return forward(request, false);
}

export async function POST(request: Request) {
  if (request.method !== "POST") return HEAD();
  const url = new URL(request.url);
  if (url.pathname.startsWith(prefix + sourcePath)) return sources(request);
  if (url.pathname.startsWith(prefix + videoPath)) return video(request);
  if (url.pathname !== prefix + analysisPath || url.search) return failure(404, "Unsupported route or query");
  if (request.headers.get("sec-fetch-site") === "cross-site") return failure(403, "Cross-site upload");
  return forward(request, true);
}

async function forward(request: Request, upload: boolean) {
  const timeout = AbortSignal.timeout(upload ? 120000 : 8000);
  const signal = AbortSignal.any([request.signal, timeout]);
  try {
    const base = process.env.PARKVISION_API_URL ?? "http://127.0.0.1:8000";
    const target = upload ? new URL(analysisPath, base) : resolveTarget(new URL(request.url), base);
    if (!target) return failure(404, "Unsupported route or query");
    const init: RequestInit = {};
    if (upload) {
      const type = request.headers.get("content-type") ?? "";
      if (!/^multipart\/form-data;\s*boundary=(?:"[^"]{1,70}"|[\w'+.\-]{1,70})$/i.test(type) || !request.body)
        return failure(415, "Expected multipart form data");
      const limit = 11 * 1024 * 1024;
      if (Number(request.headers.get("content-length")) > limit) return failure(413, "Request too large");
      const reader = request.body.getReader();
      const cancel = () => { void reader.cancel().catch(() => {}); };
      signal.addEventListener("abort", cancel, { once: true });
      const chunks: Uint8Array<ArrayBuffer>[] = [];
      let bytes = 0;
      try {
        while (true) {
          signal.throwIfAborted();
          const { done, value } = await reader.read();
          if (done) break;
          bytes += value.byteLength;
          if (bytes > limit) {
            cancel();
            return failure(413, "Request too large");
          }
          chunks.push(new Uint8Array(value));
        }
      } finally {
        signal.removeEventListener("abort", cancel);
      }
      init.method = "POST";
      init.headers = { "Content-Type": type };
      init.body = new Blob(chunks);
    }
    const response = await fetch(target, {
      ...init,
      cache: "no-store",
      redirect: "error",
      signal,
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

export async function DELETE(request: Request) {
  return request.method === "DELETE" ? video(request) : HEAD();
}

async function video(request: Request) {
  const url = new URL(request.url);
  const root = prefix + videoPath;
  const suffix = url.pathname.slice(root.length);
  const method = request.method;
  const preview = suffix === "/preview";
  const allowed = method === "POST" ? preview || !suffix :
    method === "DELETE" ? /^\/[a-f0-9]{32}$/.test(suffix) :
    /^\/[a-f0-9]{32}\/(status|results|download|diagnostics\/\d{1,6})$/.test(suffix);
  if (!url.pathname.startsWith(root) || url.search || !allowed) return failure(404, "Unsupported video route");
  if (request.headers.get("sec-fetch-site") === "cross-site") return failure(403, "Cross-site request");
  const download = suffix.endsWith("/download");
  const headers = new Headers({ "Accept-Encoding": "identity" });
  const range = request.headers.get("range");
  if (download && range) {
    if (!/^bytes=(?:\d+-\d*|-\d+)$/.test(range)) return failure(416, "Invalid range");
    headers.set("Range", range);
  }
  const abort = new AbortController();
  const timer = setTimeout(() => abort.abort(), preview ? 180000 : 20000);
  try {
    const init: RequestInit & { duplex?: "half" } = {
      method, headers, redirect: "error", cache: "no-store",
      signal: AbortSignal.any([request.signal, abort.signal]),
    };
    if (method === "POST") {
      const type = request.headers.get("content-type") ?? "";
      const length = request.headers.get("content-length") ?? "";
      if (!/^\d+$/.test(length) || !request.body) return failure(411, "Content-Length required");
      const limit = preview ? Number(process.env.PARKVISION_VIDEO_MAX_MB ?? 100)+1 : 2;
      if (!Number.isFinite(limit) || Number(length) > limit*1024*1024) return failure(413, "Video request too large");
      if (preview ? !/^multipart\/form-data;\s*boundary=(?:"[^"]{1,70}"|[\w'+.\-]{1,70})$/i.test(type)
        : type !== "application/json") return failure(415, "Unexpected content type");
      headers.set("Content-Type", type);
      headers.set("Content-Length", length);
      init.duplex = "half";
      init.body = request.body;
    }
    const target = new URL(videoPath + suffix, process.env.PARKVISION_API_URL ?? "http://127.0.0.1:8000");
    const response = await fetch(target, init);
    const out = new Headers({ "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff" });
    const mime = response.headers.get("content-type")?.split(";")[0];
    if (mime === "application/json" || (download && mime === "video/mp4")) out.set("Content-Type", mime);
    else out.set("Content-Type", "application/octet-stream");
    if (download) {
      for (const name of ["accept-ranges","content-length","content-range","etag","last-modified"]) {
        const value = response.headers.get(name);
        if (value) out.set(name, value);
      }
    }
    // Keep the stream tied to the browser, without a playback deadline.
    return new Response(response.body, { status: response.status, headers: out });
  } catch {
    if (request.signal.aborted) return failure(499, "Request cancelled");
    return abort.signal.aborted ? failure(504, "Video timeout") : failure(502, "Video API unavailable");
  } finally {
    clearTimeout(timer);
  }
}

const sourcePath = "/api/v1/sources";

async function sources(request: Request) {
  const url = new URL(request.url);
  const suffix = url.pathname.slice((prefix+sourcePath).length);
  const write = request.method==="POST";
  if(url.search || (suffix && (!write || (suffix!=="/test" &&
    !/^\/[A-Za-z0-9][A-Za-z0-9_-]{0,47}\/(start|stop|restart)$/.test(suffix)))))
    return failure(404,"Unsupported source route");
  const host=request.headers.get("host") ?? "";
  const origin=request.headers.get("origin");
  if((write && !origin) || !/^(localhost|127\.0\.0\.1|\[::1\])(:[0-9]+)?$/i.test(host) ||
     (origin && origin!=="http://"+host && origin!=="https://"+host) ||
     request.headers.get("sec-fetch-site")==="cross-site") return failure(403,"Local access only");
  const key=process.env.PARKVISION_MANAGEMENT_KEY;
  if (!key || key.length<32) return failure(503,"Camera management is disabled");
  const headers=new Headers({"X-Management-Key":key});
  const init:RequestInit & {duplex?:"half"}={method:request.method,headers,
    signal:AbortSignal.any([request.signal,AbortSignal.timeout(30000)]),redirect:"error",cache:"no-store"};
  if(write){
    const length=request.headers.get("content-length") ?? "";
    if(!request.body || !/^\d+$/.test(length)) return failure(411,"Content-Length required");
    if(Number(length)>2097152) return failure(413,"Configuration too large");
    if(request.headers.get("content-type")!=="application/json") return failure(415,"JSON required");
    headers.set("content-type","application/json");
    headers.set("content-length",length);
    init.duplex="half";
    init.body=request.body;
  }
  try {
    const target=new URL(sourcePath+suffix,process.env.PARKVISION_API_URL ?? "http://127.0.0.1:8000");
    const upstream=await fetch(target,init);
    return new Response(upstream.body,{status:upstream.status,headers:{"Cache-Control":"no-store",
      "Content-Type":"application/json","X-Content-Type-Options":"nosniff"}});
  } catch {
    return failure(502,"Source service unavailable");
  }
}
