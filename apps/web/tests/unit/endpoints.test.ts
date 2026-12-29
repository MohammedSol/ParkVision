import { describe, expect, it } from "vitest";
import { resolveTarget, prefix, routes } from "@/lib/api/endpoints";

const resolve = (path: string) => resolveTarget(new URL("http://local" + prefix + path), "http://api:8000");

describe("allowlist", () => {
  it.each(Object.keys(routes))("maps %s to the configured origin", pattern => {
    const path = pattern.replace("{id}", "CAM-01");
    expect(resolve(path)?.href).toBe("http://api:8000" + path);
  });
  it.each(["//evil.com", "/docs", "/api/v1/cameras/a/delete", "/health?url=evil",
    "/api/v1/cameras/%2Fetc", "/api/v1/cameras/%5c", "/api/v1/cameras/%252F",
    "/api/v1/cameras/%00", "/api/v1/cameras/%", "/api/v1/cameras//status",
    "/api/v1/cameras/a/history?limit=1&limit=2", "/api/v1/cameras/a/analytics?limit=1",
  ])("refuses %s", path => expect(resolve(path)).toBeUndefined());
});
