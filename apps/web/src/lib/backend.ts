import "server-only";

import type { BackendHealth } from "@/types/health";

export async function getBackendHealth(): Promise<BackendHealth> {
  try {
    const baseUrl = process.env.PARKVISION_API_URL ?? "http://127.0.0.1:8000";
    const response = await fetch(new URL("/health", baseUrl), {
      cache: "no-store",
      signal: AbortSignal.timeout(2500),
    });
    if (response.ok) {
      const health = await response.json();
      if (
        health?.status === "ok" &&
        health.service === "parkvision-api" &&
        typeof health.version === "string" &&
        health.version.length > 0
      ) {
        return { connected: true, version: health.version };
      }
    }
  } catch {
    return { connected: false };
  }
  return { connected: false };
}
