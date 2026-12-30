"use client";

import Image from "next/image";
import { useRef, useState, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { Undo2, Trash2 } from "lucide-react";
import { Card, Select, LoadingSkeleton } from "@/components/ui/primitives";
import { get } from "@/lib/api/client";
import { compatible, download, nextId, pixel, validPolygon, type Parking, type Size } from "./geometry";
import "./analysis.css";

type Draft = Parking & { points: number[][]; editing?: string };

export function ParkingEditor({ photo, busy, children, layout }: {
  photo: Size & { src: string };
  busy: boolean;
  layout?: Parking;
  children: (payload: string, ready: boolean) => ReactNode;
}) {
  const { width, height } = photo;
  const resolution = { width, height };
  const initial = { camera_id: "custom", resolution, rois: [], points: [] };
  const [history, setHistory] = useState<Draft[]>([layout ? {...layout,points:[]} : initial]);
  const [existing, setExisting] = useState(false);
  const [selected, setSelected] = useState("");
  const [confirmed, setConfirmed] = useState("");
  const [issue, setIssue] = useState("");
  const [focusId, setFocus] = useState("");
  const importer = useRef<HTMLInputElement>(null);
  const draft = history[history.length-1];
  const cameras = useQuery({ queryKey: ["analysis-cameras"], enabled: existing,
    queryFn: ({ signal }) => get("/api/v1/cameras", { signal }), staleTime: 60000, refetchOnWindowFocus: false });
  const camera = cameras.data?.find(c => c.id === selected) ?? cameras.data?.[0];
  const id = camera?.id ?? "";
  const spaces = useQuery({ queryKey: ["analysis-spaces", id], enabled: existing && !!id,
    queryFn: ({ signal }) => get("/api/v1/cameras/{id}/spaces", { id, signal }),
    refetchOnWindowFocus: false, refetchOnReconnect: false });
  const rois = existing ? (spaces.data ?? []).filter(r => r.active && r.camera_id === id)
    .map(r => ({ id: r.roi_id, points: r.polygon })) : draft.rois;
  const doc = { camera_id: existing ? id : draft.camera_id, resolution, rois };
  const payload = JSON.stringify(doc);
  const valid = compatible(doc, resolution) && payload.length <= 500000;
  const points = existing ? [] : draft.points;
  const editing = !existing && draft.editing;
  const pending = !!editing || points.length > 0;
  const current = rois.find(r => r.id === focusId) ?? rois.at(-1);
  const ready = valid && !pending && (!existing || (confirmed === payload && !spaces.isFetching &&
    !spaces.isError && !cameras.isError && !cameras.isFetching));

  function update(next: Draft) {
    setIssue("");
    setHistory(h => [...h.slice(-100), next]);
  }

  async function load(file?: File) {
    if (!file) return;
    try {
      if (file.size > 500000) throw Error();
      const data: Parking = JSON.parse(await file.text());
      if (!compatible(data,resolution)) throw Error();
      update({ camera_id: data.camera_id, resolution, rois: data.rois.map(({ id, points }) => ({ id, points })), points: [] });
      setFocus("");
    } catch {
      setIssue("Invalid JSON, polygons or resolution. Use a matching ROI document up to 500 KB.");
    }
  }

  function finish() {
    const name = draft.editing ?? nextId(rois);
    const region = { id: name, points };
    const next = editing ? rois.map(r => r.id === name ? region : r) : [...rois,region];
    update({ ...draft, rois: next, points: [], editing: undefined });
    setFocus(name);
  }

  return <>
    <fieldset disabled={busy} className="ia-work">
      <Card className="ia-canvas">
        <div className="ia-row"><h2 className="ia-grow">Parking regions</h2><span className="eyebrow">{rois.length} spaces</span></div>
        <div className="ia-photo">
          <Image alt="Original parking view" unoptimized src={photo.src} width={width} height={height}/>
          <svg viewBox={`0 0 ${width} ${height}`} aria-label="Parking space polygons" data-draw={!existing && !busy}
            onClick={e => {
              if (busy || existing || points.length >= 128) return;
              const point = pixel(e.clientX,e.clientY,e.currentTarget.getBoundingClientRect(),resolution);
              update({ ...draft, points: [...points,point] });
            }}>
            {rois.filter(r => r.id !== editing && validPolygon(r.points,resolution)).map(r =>
              <g key={r.id} data-focus={!existing && current?.id === r.id}>
                <polygon points={r.points.map(p => p.join(",")).join(" ")} />
                <text x={r.points.reduce((n,p) => n+p[0],0)/r.points.length}
                  y={r.points.reduce((n,p) => n+p[1],0)/r.points.length}
                  fontSize={width/70}>{r.id}</text>
              </g>)}
            <polyline points={points.map(p => p.join(",")).join(" ")}/>
            {points.map(([x,y],i) => <circle key={i} cx={x} cy={y} r={width/180}/>)}
          </svg>
        </div>
        <p>{existing ? "Active regions only. Check alignment before running." :
          "Click each corner in order, then finish the space. Do not repeat the first corner."}</p>
      </Card>
      <Card className="ia-tools">
        <h2>Parking configuration</h2>
        <div className="ia-row">{[false,true].map(mode => <button key={String(mode)}
          aria-pressed={existing === mode} onClick={() => { setExisting(mode); setConfirmed(""); setIssue(""); }}>
          {mode ? "Existing Parking" : "Custom Parking"}</button>)}</div>
        {existing ? <>
          {cameras.isLoading ? <LoadingSkeleton/> : cameras.isError ? <button onClick={() => cameras.refetch()}>Retry camera list</button> :
            !camera ? <p>No registered cameras.</p> : <>
              <Select label="Camera" value={id} onChange={e => { setSelected(e.target.value); setConfirmed(""); }}>
                {cameras.data?.map(c => <option key={c.id} value={c.id}>{c.id} · {c.name}</option>)}
              </Select>
              {spaces.isFetching ? <LoadingSkeleton/> : spaces.isError ? <button onClick={() => spaces.refetch()}>Retry regions</button> :
                !rois.length ? <p>No active spaces.</p> : !valid ? <p role="alert">Invalid regions or image too small for this camera.</p> :
                <>
                  <p>Region bounds fit. Camera resolution and framing are unavailable from the API. A crop, resize or different viewpoint can invalidate results.</p>
                  <label><input type="checkbox" checked={confirmed === payload}
                    onChange={e => setConfirmed(e.target.checked ? payload : "")}/> I verified the original resolution and framing.</label>
                </>}
            </>}
        </> : <>
          <div className="ia-row">
            <input hidden type="file" accept=".json" aria-label="ROI document" ref={importer}
              onChange={e => { void load(e.target.files?.[0]); e.target.value = ""; }}/>
            <button onClick={() => importer.current?.click()}>Import JSON</button>
            <button disabled={!valid || pending} onClick={() => download("parking-regions", doc)}>Export JSON</button>
          </div>
          <p role="status">{editing ? "Redrawing" : "Next space"} {editing || nextId(rois)} · {points.length} vertices</p>
          <div className="ia-row">
            <button disabled={!validPolygon(points,resolution) || (!editing && rois.length >= 500)} onClick={finish}>Finish space</button>
            <button disabled={history.length < 2} onClick={() => setHistory(h => h.slice(0,-1))}><Undo2 size={15}/>Undo</button>
            <button disabled={!rois.length && !pending} onClick={() => update(initial)}>Reset</button>
          </div>
          {points.length >= 3 && !validPolygon(points,resolution) && <p role="alert">Use a simple polygon without duplicate points or crossing edges.</p>}
          {current && !pending && <>
            <Select label="Selected space" value={current.id} onChange={e => setFocus(e.target.value)}>
              {rois.map(r => <option key={r.id}>{r.id}</option>)}
            </Select>
            <div className="ia-row">
              <button onClick={() => update({ ...draft, editing: current.id })}>Redraw</button>
              <button onClick={() => update({ ...draft, rois: rois.filter(r => r !== current) })}><Trash2 size={15}/>Delete</button>
            </div>
          </>}
          {issue && <p role="alert">{issue}</p>}
        </>}
      </Card>
    </fieldset>
    {children(payload,ready)}
  </>;
}
