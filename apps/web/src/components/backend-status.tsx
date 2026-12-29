"use client";

import { useQuery } from "@tanstack/react-query";
import { Server, ServerOff } from "lucide-react";
import { get } from "@/lib/api/client";
import type { BackendHealth } from "@/types/health";

export function BackendStatus({ health }: { health: BackendHealth }) {
  const check = useQuery<BackendHealth>({
    queryKey: ["backend-health"],
    initialData: health,
    staleTime: 15000,
    refetchInterval: 30000,
    networkMode: "always",
    queryFn: async ({ signal }) => {
      const result = await get("/health", { signal, timeoutMs: 2500 });
      return result.status === "ok" && result.service === "parkvision-api" &&
        typeof result.version === "string" && result.version.length > 0
        ? { connected: true, version: result.version } : { connected: false };
    },
  });
  const connected = !check.isError && check.data.connected;
  const Icon = connected ? Server : ServerOff;
  return (
    <span role="status" className="connection" data-backend-status={connected ? "connected" : "unavailable"}>
      <Icon size={16} aria-hidden="true" />
      API {connected ? "connected" : "unavailable"}
    </span>
  );
}
