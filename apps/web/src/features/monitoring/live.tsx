"use client";

import { memo, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { Maximize, RefreshCw, ImageOff } from "lucide-react";
import { Button, Card, DataTable, EmptyState, ErrorState, LoadingSkeleton, MetricCard, PageHeader, Select, StatusBadge } from "@/components/ui/primitives";
import { get, ApiError } from "@/lib/api/client";
import { categories, connection, managed, rate, source, utc } from "../overview/model";
import { message, readCamera, yolo, type Reading } from "./read";
import "./live.css";

function subscribe(update: () => void) {
  const events = ["online", "offline"];
  document.addEventListener("visibilitychange", update);
  events.forEach(event => window.addEventListener(event, update));
  return () => {
    document.removeEventListener("visibilitychange", update);
    events.forEach(event => window.removeEventListener(event, update));
  };
}

function Freshness({ stale }: { stale?: boolean | null }) {
  return <StatusBadge state={stale == null ? "unknown" : stale ? "stale" : "fresh"} />;
}

const Capture = memo(function Capture({ blob, id }: { blob: Blob; id: number }) {
  const [failed, setFailed] = useState(false);
  const stage = useRef<HTMLDivElement>(null);
  if (failed) return <p role="alert">Image could not be displayed</p>;
  return (
    <div className="capture" ref={stage}>
      {/* Native img owns the Blob URL for exactly the lifetime of this DOM node. */}
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img alt={"Annotated parking snapshot " + id} onError={() => setFailed(true)}
        ref={node => {
          if (!node) return;
          const url = URL.createObjectURL(blob);
          node.src = url;
          return () => URL.revokeObjectURL(url);
        }} />
      {document.fullscreenEnabled && <button aria-label="Toggle fullscreen" className="icon-btn"
        onClick={() => void (document.fullscreenElement ? document.exitFullscreen() :
          stage.current?.requestFullscreen())?.catch(() => {})}><Maximize size={18} /></button>}
    </div>
  );
});

function Monitor({ id, enabled, reload }: { id: string; enabled: boolean; reload: () => void }) {
  const reading = useQuery({
    queryKey: ["monitor", id], queryFn: ({ signal }) => readCamera(id, signal),
    gcTime: 0, refetchInterval: 3000, refetchIntervalInBackground: false,
    refetchOnWindowFocus: false, refetchOnReconnect: "always", retry: false,
  });
  const spaces = useQuery({
    queryKey: ["live-spaces", id], queryFn: ({ signal }) => get("/api/v1/cameras/{id}/spaces", { id, signal }),
    refetchInterval: 60000, gcTime: 0,
  });
  const missing = reading.error instanceof ApiError && reading.error.status === 404;
  useEffect(() => { if (missing) reload(); }, [missing, reload]);
  const data = reading.data;
  return <>
    <div className="live-actions">
      <span>{enabled ? "Enabled" : "Disabled"} · JPEG snapshots · 3 s refresh</span>
      <Button disabled={reading.isFetching || spaces.isFetching} onClick={() => {
        void reading.refetch(); void spaces.refetch(); reload();
      }}><RefreshCw size={16} /> Refresh</Button>
    </div>
    {reading.error && <ErrorState title={message(reading.error)}>Retrying automatically.</ErrorState>}
    {reading.isPending && <LoadingSkeleton />}
    {data && !missing && <Observation reading={data} enabled={enabled} failed={reading.isError}
      active={spaces.isError ? undefined : spaces.data?.filter(space => space.active).length} />}
  </>;
}

function Observation({ reading, enabled, failed, active }: {
  reading: Reading; enabled: boolean; failed: boolean; active?: number;
}) {
  const { status: s, snapshot: snap, frame, reason } = reading;
  const [, tick] = useState(0);
  const heartbeat = s.last_heartbeat;
  const limit = s.stale_after_seconds * 1000;
  useEffect(() => {
    const timer = setInterval(() => tick(n => n + 1), 500);
    return () => clearInterval(timer);
  }, []);
  const now = new Date().getTime();
  const expired = (date: string) => now >= Date.parse(date) + limit;
  const beatStale = failed || (!!heartbeat && expired(heartbeat)) || s.heartbeat_stale;
  const stale = failed || !enabled || (!!snap && snap.is_stale === false && expired(snap.timestamp)) ||
    beatStale === true || s.is_stale === true || snap?.is_stale;
  const visible = frame && snap && stale === false && beatStale === false;
  const pipeline = snap?.pipeline_version ?? s.pipeline_version;
  const hasIoU = pipeline === yolo || managed(pipeline);
  const synthetic = frame?.synthetic || source(pipeline).startsWith("Synthetic");
  const rows = Object.values(snap?.states ?? {});
  return <>
    <div className="live-grid">
      <Card className="viewer">
        <div className="live-caption">
          <h2>Last saved observation</h2>
          {synthetic && <strong>Simulation · Synthetic Demo</strong>}
          <Freshness stale={stale} />
        </div>
        <div className="live-stage">
          {visible ? <Capture key={snap.id} blob={frame.blob} id={snap.id} /> :
            <div role="status"><ImageOff /><p>{failed ? "Image unavailable" : reason ?? "Observation expired"}</p></div>}
        </div>
        <div className="live-caption">
          {categories.slice(0,3).map(c => <StatusBadge key={c.key} state={c.key} />)}
          <span>Snapshot {snap ? "#" + snap.id : "—"}</span>
        </div>
      </Card>
      <Card className="supervision">
        <h2>Supervision</h2>
        <dl>
          <dt>Camera</dt><dd>{failed || (s.camera_status === "ONLINE" && beatStale) ? "Unknown" : connection(s) ?? "Unknown"}</dd>
          <dt>Worker</dt><dd>{failed ? "Unknown" : s.worker_status ?? "Unknown"}</dd>
          <dt>Heartbeat</dt><dd><Freshness stale={beatStale} /></dd>
          <dt>Last heartbeat</dt><dd>{heartbeat ? utc(heartbeat) : "—"}</dd>
          <dt>Last observation</dt><dd>{snap ? utc(snap.timestamp) : "—"}</dd>
          <dt>Pipeline</dt><dd>{pipeline ?? "—"}</dd>
          <dt>Source type</dt><dd>{source(pipeline)}</dd>
        </dl>
        {pipeline === yolo && <p>See the image banner for the recorded or IP source.</p>}
        {s.last_error && <p role="alert">Worker reported an error.</p>}
      </Card>
    </div>
    <section className="live-metrics" aria-label="Camera metrics">
      <MetricCard label="Active Parking Spaces" value={active} />
      <MetricCard label="Free Spaces" value={snap ? snap.known_count - snap.occupied_count : null} />
      <MetricCard label="Occupied Spaces" value={snap?.occupied_count} />
      <MetricCard label="Unknown Spaces" value={snap?.unknown_count} />
      <MetricCard label="Occupancy Rate" value={rate(snap?.occupancy_ratio ?? null)} />
    </section>
    {snap && rows.length > 0 && <DataTable title="Parking space states">
      <thead><tr><th>Parking space</th><th>Confirmed state</th>{hasIoU && <th>Raw IoU</th>}<th>Evidence</th></tr></thead>
      <tbody>{rows.map(row => <tr key={row.roi_id}>
        <th scope="row">{row.roi_id}</th><td><StatusBadge state={row.status === "FREE" ? "free" : row.status === "OCCUPIED" ? "occupied" : "unknown"} /></td>
        {hasIoU && <td>{row.confidence ?? "—"}</td>}<td>{row.evidence}</td>
      </tr>)}</tbody>
    </DataTable>}
  </>;
}

export function Live() {
  const params = useSearchParams();
  const running = useSyncExternalStore(subscribe, () => !document.hidden && navigator.onLine, () => true);
  const cameras = useQuery({
    queryKey: ["live-cameras"], queryFn: ({ signal }) => get("/api/v1/cameras", { signal }),
    refetchInterval: 30000, enabled: running, gcTime: 0,
  });
  const list = cameras.data ?? [];
  const id = params.get("camera") ?? list[0]?.id;
  const current = list.find(item => item.id === id);
  return <div className="live">
    <PageHeader title="Live Monitoring">
      {list.length > 0 && <Select label="Camera" value={current?.id ?? ""} onChange={event =>
        window.history.replaceState(null, "", "/live?camera=" + encodeURIComponent(event.target.value))}>
        {!current && <option value="" disabled>Select a camera</option>}
        {list.map(c => <option key={c.id} value={c.id}>{c.id} · {c.name}{c.enabled ? "" : " (disabled)"}</option>)}
      </Select>}
    </PageHeader>
    {!running ? <EmptyState title="Monitoring paused">Return to this tab or reconnect to resume.</EmptyState> :
      cameras.isPending ? <LoadingSkeleton /> :
      cameras.isError ? <ErrorState title={message(cameras.error)}><Button onClick={() => void cameras.refetch()}>Retry</Button></ErrorState> :
      !list.length ? <EmptyState title="No cameras configured" /> :
      !current ? <EmptyState title="Camera not found">Choose an available camera.</EmptyState> :
      <Monitor key={current.id} id={current.id} enabled={current.enabled} reload={cameras.refetch} />}
  </div>;
}
