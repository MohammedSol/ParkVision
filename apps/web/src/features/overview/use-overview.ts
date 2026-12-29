import { useQuery } from "@tanstack/react-query";
import { get } from "@/lib/api/client";
import type { StatusMap } from "./model";

const polling = {
  refetchInterval: 10000,
  refetchIntervalInBackground: false,
  refetchOnReconnect: true,
  refetchOnWindowFocus: true,
  retry: false,
};

export async function readStatuses(ids: string[], signal: AbortSignal) {
  const result: StatusMap = new Map();
  // Bound concurrency while allowing one camera to fail independently.
  for (let i = 0; i < ids.length; i += 3) {
    signal.throwIfAborted();
    const batch = ids.slice(i, i + 3);
    const responses = await Promise.allSettled(batch.map(id =>
      get("/api/v1/cameras/{id}/status", { id, signal, timeoutMs: 4000 })));
    signal.throwIfAborted();
    responses.forEach((item, index) => {
      if (item.status === "fulfilled" && item.value.camera_id === batch[index]) {
        result.set(batch[index], item.value);
      }
    });
  }
  return result;
}

export function useOverview() {
  const summary = useQuery({
    ...polling, queryKey: ["overview"],
    queryFn: ({ signal }) => get("/api/v1/overview", { signal }),
  });
  const ids = summary.data?.cameras.map(item => item.camera_id) ?? [];
  const enabled = ids.length > 0 && !summary.isError;
  const names = useQuery({
    ...polling, enabled, queryKey: ["camera-names", ids], refetchInterval: 60000,
    queryFn: ({ signal }) => get("/api/v1/cameras", { signal }),
  });
  const statuses = useQuery({
    ...polling, enabled, queryKey: ["camera-statuses", ids],
    queryFn: ({ signal }) => readStatuses(ids, signal),
  });
  function refresh() {
    void summary.refetch();
    if (enabled) {
      void names.refetch();
      void statuses.refetch();
    }
  }
  return { summary, names, statuses, refresh,
    busy: summary.isFetching || names.isFetching || statuses.isFetching };
}
