import type { paths } from "@/generated/openapi";

export const prefix = "/api/parkvision";
export const analysisPath = "/api/v1/analyze/image" satisfies keyof paths;
export const videoPath = "/api/v1/analyze/video" satisfies keyof paths;
export type GetPath = Exclude<keyof paths, typeof analysisPath | `${typeof videoPath}${string}` | "/api/v1/sources" | `/api/v1/sources/${string}`>;
export const routes = {
  "/": [],
  "/health": [],
  "/api/v1/health/ready": [],
  "/api/v1/overview": [],
  "/api/v1/cameras": [],
  "/api/v1/cameras/{id}": [],
  "/api/v1/cameras/{id}/spaces": [],
  "/api/v1/cameras/{id}/status": [],
  "/api/v1/cameras/{id}/occupancy": [],
  "/api/v1/cameras/{id}/frame": [],
  "/api/v1/cameras/{id}/history": ["start", "end", "limit", "offset"],
  "/api/v1/cameras/{id}/analytics": ["start", "end", "granularity", "high_threshold"],
} as const satisfies { [P in GetPath]: readonly (keyof NonNullable<paths[P]["get"]["parameters"]["query"]>)[] };

export function cameraSegment(id: string) {
  if (!id || id === "." || id === ".." || /[/\\%?#]/.test(id) ||
      Array.from(id).some(c => c.charCodeAt(0) < 32 || c.charCodeAt(0) === 127)) {
    throw new TypeError("Invalid camera ID");
  }
  return encodeURIComponent(id);
}

export function resolveTarget(url: URL, base: string) {
  const raw = url.pathname.slice(prefix.length) || "/";
  if (!url.pathname.startsWith(prefix) || !raw.startsWith("/")) return;
  const segments = raw.split("/");
  const camera = raw.startsWith("/api/v1/cameras/");
  const pattern = [...segments];
  if (camera) pattern[4] = "{id}";
  const path = pattern.join("/");
  if (!Object.hasOwn(routes, path)) return;
  if (camera) {
    try {
      segments[4] = cameraSegment(decodeURIComponent(segments[4]));
    } catch {
      return;
    }
  }
  const allowed: readonly string[] = routes[path as GetPath];
  const target = new URL(base);
  target.pathname = segments.join("/");
  target.search = "";
  for (const [key, value] of url.searchParams) {
    if (!allowed.includes(key) || target.searchParams.has(key)) return;
    target.searchParams.set(key, value);
  }
  return target;
}
