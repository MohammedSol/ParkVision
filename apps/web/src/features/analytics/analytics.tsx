"use client";

import { useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { Button, EmptyState, ErrorState, LoadingSkeleton, PageHeader, Select } from "@/components/ui/primitives";
import { get } from "@/lib/api/client";
import { preset, validRange, type Filters } from "./model";
import { Report } from "./report";
import "./analytics.css";

function update(filters: Filters, range: string) {
  window.history.replaceState(null, "", "/analytics?" + new URLSearchParams({ ...filters, range }));
}

export function AnalyticsPage() {
  const params = useSearchParams();
  const [initial] = useState(() => preset(7));
  const cameras = useQuery({
    queryKey: ["analytics-cameras"], queryFn: ({ signal }) => get("/api/v1/cameras", { signal }),
    refetchInterval: 15000, staleTime: 60000, retry: false, networkMode: "always",
  });
  const list = cameras.data ?? [];
  const filters: Filters = {
    camera: params.get("camera") ?? list[0]?.id ?? "",
    granularity: params.get("granularity") === "day" ? "day" : "hour",
    start: params.get("start") ?? initial.start, end: params.get("end") ?? initial.end,
  };
  const range = params.get("range") ?? (params.has("start") || params.has("end") ? "custom" : "7");
  const rolling = ["1","7","30"].includes(range);
  const [paused,setPaused] = useState(false);
  const [clock,setClock] = useState(() => Date.now());
  useEffect(() => {
    if (!rolling || paused) return;
    const timer = window.setInterval(()=>setClock(Date.now()),10000);
    return ()=>window.clearInterval(timer);
  },[rolling,paused]);
  if (rolling) Object.assign(filters,preset(Number(range), clock+60000));
  const valid = list.some(c => c.id === filters.camera);
  return <div className="analytics">
    <PageHeader title="Analytics"><p>Explore saved occupancy observations by camera.</p></PageHeader>
    {cameras.isLoading && <LoadingSkeleton />}
    {cameras.isError && <ErrorState title="Camera list unavailable">
      <Button onClick={() => void cameras.refetch()}>Retry</Button>
    </ErrorState>}
    {cameras.data && !list.length && <EmptyState title="No cameras configured" />}
    {list.length > 0 && <>
      <section className="surface an-filters" aria-label="Filters">
        <Select label="Camera" value={valid ? filters.camera : ""} onChange={e => update({ ...filters, camera: e.target.value },range)}>
          {!valid && <option value="" disabled>Camera not found</option>}
          {list.map(c => <option key={c.id} value={c.id}>{c.id} · {c.name}{!c.enabled && " (disabled)"}</option>)}
        </Select>
        <Select label="Period" value={range} onChange={e => {
          const key = e.target.value;
          update(key === "custom" ? filters : { ...filters, ...preset(Number(key)) },key);
        }}>
          <option value="1">Last 24 Hours</option><option value="7">Last 7 Days</option>
          <option value="30">Last 30 Days</option><option value="custom">Custom Date Range</option>
        </Select>
        <Select label="Granularity" value={filters.granularity}
          onChange={e => update({ ...filters, granularity: e.target.value === "hour" ? "hour" : "day" },range)}>
          <option value="hour">Hourly</option><option value="day">Daily</option>
        </Select>
        {(["start","end"] as const).map(key => <label className="field" key={key}>
          {key === "start" ? "Start UTC · inclusive" : "End UTC · exclusive"}
          <input type="datetime-local" required value={filters[key]}
            onChange={e => update({ ...filters, [key]: e.target.value }, "custom")} />
        </label>)}
        <Button onClick={() => update({ camera: list[0].id, granularity: "hour", ...preset(7) }, "7")}>Reset Filters</Button>
      </section>
      {!valid ? <ErrorState title="Camera not found">Select an available camera.</ErrorState> :
        !validRange(filters) ? <ErrorState title="Invalid date range">Enter a UTC start before the exclusive end.</ErrorState> :
        <Report key={JSON.stringify(filters)} filters={filters} rolling={rolling} pause={setPaused} />}
    </>}
  </div>;
}
