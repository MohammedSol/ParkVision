import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { RefreshCw } from "lucide-react";
import { Button, Card, DataTable, EmptyState, ErrorState, LoadingSkeleton, MetricCard } from "@/components/ui/primitives";
import { ApiError, get } from "@/lib/api/client";
import { rate, utc } from "../overview/model";
import { extremes, pageSize, provenance, type Filters, type Analytics } from "./model";
import { Trend } from "./charts";

function Summary({ data, filters }: { data: Analytics; filters: Filters }) {
  const s = data.summary;
  const { high, low } = extremes(data.periods);
  return <>
    <section className="an-metrics" aria-label="Historical metrics">
      <MetricCard label="Average Occupancy Rate" value={rate(s.average_occupancy)} />
      <MetricCard label="Peak Observed Occupancy" value={rate(s.maximum)} />
      <MetricCard label="Lowest Observed Occupancy" value={rate(s.minimum)} />
      <MetricCard label="Total Snapshots" value={s.snapshot_count} />
      <MetricCard label="Data Coverage" value={rate(s.coverage)} />
      <MetricCard label="Valid Observations" value={s.sample_count} />
    </section>
    <p>Each valid snapshot counts once. Peak and lowest are individual observations. Charts show UTC period averages.</p>
    {high && low ? <>
      <Trend data={data} filters={filters} />
      <div className="an-periods">
        <Trend data={data} filters={filters} bars />
        <Card className="an-insights">
          <h2>Period averages</h2>
          {([["Highest",high],["Lowest",low]] as const).map(([label,p]) =>
            <div key={label}>{label} mean <b>{rate(p.average_occupancy)}</b><p>{utc(p.bucket_start)} · {p.sample_count} valid</p></div>)}
          <p>Orange bars mark means ≥ {rate(data.high_threshold)}. One slot shown per extreme, including ties.</p>
        </Card>
      </div>
      <p>{data.periods.length === 1 && "Only one observed period. No trend can be inferred. "}Gaps indicate missing periods or unavailable rates. Partial periods retain their calendar start.</p>
    </> : <EmptyState title="No calculable occupancy rates">All saved snapshots in this range have an undefined rate.</EmptyState>}
    <Card className="an-quality">
      <h2>Data Coverage and Quality</h2>
      <div><strong>{s.sample_count} valid</strong> · {s.snapshot_count - s.sample_count} without a rate · {s.snapshot_count} total</div>
      <progress value={s.sample_count} max={s.snapshot_count} aria-label="Valid snapshots" />
      <p>Coverage measures the share of snapshots with a calculable rate. It does not measure uptime or physical coverage. Unknown spaces are excluded from each rate.</p>
    </Card>
  </>;
}

function failure(error: unknown) {
  if (error instanceof ApiError) {
    if (error.status === 422) return "Invalid filters · Check your UTC dates";
    if (error.status === 404) return "Camera not found";
    return "API unavailable · HTTP " + error.status;
  }
  return "Network error · Check your connection";
}

export function Report({ filters: f, rolling, pause }: { filters: Filters; pause:(value:boolean)=>void; rolling:boolean }) {
  const [ends, setEnds] = useState<string[]>([]);
  useEffect(()=>{
    pause(ends.length>0);
    return ()=>pause(false);
  },[ends.length,pause]);
  const start = f.start + "Z", end = f.end + "Z", cursor = ends.at(-1) ?? end;
  const id = f.camera;
  const options = { refetchInterval: rolling && !ends.length ? 10000 : false as const, staleTime: 60000, refetchOnWindowFocus: false, retry: false, gcTime: 0 };
  const stats = useQuery({
    ...options, queryKey: ["analytics", f],
    queryFn: ({ signal }) => get("/api/v1/cameras/{id}/analytics",
      { id, signal, query: { start, end, granularity: f.granularity } }),
  });
  const history = useQuery({
    ...options, queryKey: ["history", id, start, cursor],
    queryFn: ({ signal }) => get("/api/v1/cameras/{id}/history",
      { id, signal, query: { start, end: cursor, limit: pageSize + 1, offset: 0 } }),
  });
  const empty = stats.data?.summary.snapshot_count === 0;
  const latest = useQuery({
    ...options, enabled: empty, queryKey: ["latest-history", id],
    queryFn: ({ signal }) => get("/api/v1/cameras/{id}/history", { id, signal, query: { limit: 1 } }),
  });
  const items = history.data?.items ?? [];
  const rows = items.slice(0,pageSize);
  const error = stats.error ?? history.error ?? latest.error;
  const paused = stats.isPaused || history.isPaused;
  const sources = [...new Set(rows.map(item => provenance(item.pipeline_version)))];
  return <>
    <div className="an-toolbar">
      <span>{stats.dataUpdatedAt ? "Last fetched " + utc(stats.dataUpdatedAt) : "Saved observations · UTC"}</span>
      <Button disabled={stats.isFetching || history.isFetching} onClick={() => {
        void stats.refetch(); void history.refetch(); if (empty) void latest.refetch();
      }}><RefreshCw size={15} /> Refresh</Button>
    </div>
    {(error || paused) && <ErrorState title={paused ? "API unavailable · Offline" : failure(error)}>
      {stats.data || history.data ? "Partial or cached data · Values may be outdated." : "Refresh to retry."}
    </ErrorState>}
    {stats.isLoading && <LoadingSkeleton />}
    {empty && !latest.isLoading && <EmptyState title={latest.data?.items.length === 0 ? "Empty history" : "No data for selected period"}>
      {latest.data?.items[0] && <p>Last saved observation: {utc(latest.data.items[0].timestamp)}</p>}
    </EmptyState>}
    {stats.data && !empty && <p className="an-source">Sources on this page: {sources.join(" · ") || "Not available"}. Aggregates include all pipelines in the selected range.</p>}
    {stats.data && !empty && <Summary data={stats.data} filters={f} />}
    <h2>Historical Observations</h2>
    {history.isLoading ? <LoadingSkeleton /> : history.data && <>
      {rows.length === 0 ? <p>No saved observations in this window.</p> : <DataTable title="Historical Observations">
        <thead><tr>{["Snapshot ID","Timestamp (UTC)","Free Spaces","Occupied Spaces","Unknown Spaces","Occupancy Rate","Pipeline Version","Data Source"]
          .map(title => <th key={title}>{title}</th>)}</tr></thead>
        <tbody>{rows.map(row => <tr key={row.id}><th scope="row">#{row.id}</th>
          <td>{row.timestamp.replace("T"," ").replace("Z","")}</td>
          <td>{row.known_count-row.occupied_count}</td><td>{row.occupied_count}</td><td>{row.unknown_count}</td>
          <td>{rate(row.occupancy_ratio)}</td><td>{row.pipeline_version}</td><td>{provenance(row.pipeline_version)}</td>
        </tr>)}</tbody>
      </DataTable>}
    </>}
    <div className="an-toolbar">
      <Button disabled={!ends.length} onClick={() => setEnds(ends.slice(0,-1))}>Newer</Button>
      Page {ends.length+1}
      <Button disabled={items.length <= pageSize} onClick={() => setEnds([...ends, rows[pageSize-1].timestamp])}>Older</Button>
    </div>
  </>;
}
