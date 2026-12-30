"use client";

import Link from "next/link";
import { Camera as CameraIcon, Radio, SquareParking, Gauge, RefreshCw, ArrowUpRight, FlaskConical } from "lucide-react";
import { Button, Card, DataTable, EmptyState, ErrorState, LoadingSkeleton, MetricCard, PageHeader, StatusBadge } from "@/components/ui/primitives";
import { ApiError } from "@/lib/api/client";
import { categories, connection, online, rate, source, utc, type Camera, type Status } from "./model";
import { Charts } from "./charts";
import { useOverview } from "./use-overview";
import "./overview.css";

function Freshness({ stale }: { stale: boolean | null | undefined }) {
  return stale == null ? <span>Freshness unknown</span> : <StatusBadge state={stale ? "stale" : "fresh"} />;
}

function CameraRow({ camera: c, name, status, cached }: {
  camera: Camera; name?: string; status?: Status; cached: boolean;
}) {
  const state = connection(status);
  return (
    <tr>
      <th scope="row">{c.camera_id}<small>{name ?? "Name unavailable"}</small>
        {!c.enabled && <StatusBadge state="disabled" />}</th>
      <td>{source(c.pipeline_version)}<small>{c.pipeline_version}</small></td>
      <td>{c.active_spaces}</td><td>{rate(c.occupancy_ratio)}</td>
      <td>{state === "OFFLINE" ? <StatusBadge state="offline" /> : state ?? "Unknown"}</td>
      <td>{status?.worker_status ?? "Unknown"}{status?.heartbeat_stale && <small>Stale heartbeat</small>}</td>
      <td>{c.timestamp ? <Freshness stale={cached || c.is_stale} /> : "No observations"}</td>
      <td>{c.timestamp ? <time dateTime={c.timestamp}>{utc(c.timestamp)}</time> : "—"}</td>
      <td><Link href={"/live?camera=" + encodeURIComponent(c.camera_id)} aria-label={"Live Monitoring for " + c.camera_id}>
        View <ArrowUpRight size={15} /></Link></td>
    </tr>
  );
}

export function Dashboard() {
  const { summary, names, statuses, busy, refresh } = useOverview();
  const data = summary.data;
  const cached = summary.isError || summary.isPaused;
  const statusMap = cached || statuses.isError || statuses.isPaused ? undefined : statuses.data;
  const cameraNames = new Map(names.data?.map(c => [c.id, c.name]));
  const cameras = data?.cameras ?? [];
  const count = online(cameras, statusMap);
  const partial = names.isError || statuses.isError || cameras.some(c =>
    !cameraNames.has(c.camera_id) || !statusMap?.has(c.camera_id));
  const waiting = !cached && (statuses.isPending || names.isPending);
  const unavailable = summary.isPaused || (summary.error instanceof ApiError && summary.error.status >= 502);
  const totals = data?.totals;

  return (
    <div className="overview">
      <PageHeader title="Overview">
        <div className="ov-actions">
          <span>Last updated: {summary.dataUpdatedAt ? utc(summary.dataUpdatedAt) : "—"}</span>
          <Button onClick={refresh} disabled={busy}><RefreshCw size={15} /> Refresh</Button>
        </div>
      </PageHeader>
      {cached && <ErrorState title={unavailable ? "API unavailable" : "Could not refresh overview"}>
        {data ? "Showing the last saved response. Data may be outdated." : "Check your connection and refresh."}
      </ErrorState>}
      {!data && !cached && <LoadingSkeleton />}
      {data && !cameras.length && <EmptyState title="No cameras configured">Camera information will appear here after setup.</EmptyState>}
      {data && totals && cameras.length > 0 && <>
        <div className="ov-info">
          {cameras.some(c => source(c.pipeline_version)==="Recorded Video Replay") &&
            <strong>Includes recorded playback</strong>}
          {cameras.some(c => source(c.pipeline_version).startsWith("Synthetic")) &&
            <strong><FlaskConical size={16} /> Includes synthetic data</strong>}
          <span>Last saved observations</span><Freshness stale={cached || data.is_stale} />
          {!cameras.some(c => c.timestamp) && <span>No observations</span>}
          {waiting ? <span>Checking cameras…</span> : partial && !cached && <span role="status">Partial data · Camera details unavailable</span>}
        </div>
        <section className="ov-metrics" aria-label="Parking metrics">
          <MetricCard label="Total Cameras" value={data.camera_count}><CameraIcon /><p>{data.enabled_camera_count} enabled</p></MetricCard>
          <MetricCard label="Online Cameras" value={count.value}><Radio /><p>{waiting ? "Checking status…" :
            count.unknown ? count.confirmed + " confirmed · " + count.unknown + " unknown" : "Confirmed by heartbeat"}</p></MetricCard>
          <MetricCard label="Active Parking Spaces" value={totals.active_spaces}><SquareParking /><p>Enabled cameras only</p></MetricCard>
          <MetricCard label="Global Occupancy Rate" value={rate(totals.occupancy_ratio)}><Gauge />
            <p>{totals.occupancy_ratio == null ? "Rate unavailable" : "Occupied / known spaces"}</p></MetricCard>
          {categories.map(item => <MetricCard key={item.key} label={item.name + " Spaces"} value={totals[item.key]}>
            <i style={{ background: item.color }} />
          </MetricCard>)}
        </section>
        <Charts data={data} />
        <Card className="camera-list">
          <h2>Camera Status</h2>
          <DataTable title="Camera Status">
            <thead><tr>{["Camera", "Source type", "Active spaces", "Occupancy", "Connection", "Worker", "Freshness", "Last observation", "Monitoring"]
              .map(title => <th scope="col" key={title}>{title}</th>)}</tr></thead>
            <tbody>{cameras.map(c => <CameraRow key={c.camera_id} camera={c} name={cameraNames.get(c.camera_id)}
              status={statusMap?.get(c.camera_id)} cached={cached} />)}</tbody>
          </DataTable>
          <p>Times in UTC. “—” means unavailable. Occupancy excludes unknown and unobserved spaces.</p>
        </Card>
      </>}
    </div>
  );
}
