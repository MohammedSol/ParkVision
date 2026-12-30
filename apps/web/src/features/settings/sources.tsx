"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import type { components } from "@/generated/openapi";
import { Button, Card, Select } from "@/components/ui/primitives";
import { get, videoApi } from "@/lib/api/client";
import { prefix } from "@/lib/api/endpoints";
import type { Parking } from "../image-analysis/geometry";
import { ParkingEditor } from "../image-analysis/parking-editor";
import { failure } from "../video-analysis/model";
import { utc } from "../overview/model";

type Schema = components["schemas"];
type Source = Schema["Source"];
type Inventory = Schema["Inventory"];

async function request<T>(path = "", data?: object): Promise<T> {
  const response = await fetch(prefix + "/api/v1/sources" + path, {
    cache: "no-store", redirect: "error", signal: AbortSignal.timeout(32000),
    ...(data && { method: "POST", headers: {"Content-Type":"application/json"}, body: JSON.stringify(data) }),
  });
  if (!response.ok) {
    const detail = (await response.json().catch(() => ({}))).detail;
    throw Error(typeof detail === "string" ? detail : "Source service unavailable");
  }
  return response.status === 202 ? Promise.resolve(undefined as T) : response.json();
}

export function Sources() {
  const [reset, setReset] = useState(0);
  const [selected, select] = useState<string>();
  const inventory = useQuery({queryKey:["sources"], queryFn:() => request<Inventory>(),
    retry:false, refetchInterval:q => q.state.error ? false : 3000});
  const data = inventory.data;
  const id = selected ?? data?.active ?? data?.sources[0]?.camera_id ?? "";
  const current = data?.sources.find(s => s.camera_id === id);
  return <Card id="camera-sources" className="source-panel">
    <h2>Camera Source Configuration</h2>
    {inventory.isError ? <p>Management unavailable. Enable the local vision API. <Button onClick={() => inventory.refetch()}>Retry connection</Button></p> :
      !data ? <p>Checking worker…</p> : <>
        <Select label="Managed source" value={id} onChange={e => select(e.target.value)}>
          <option value="">New source</option>
          {data.sources.map(s => <option key={s.camera_id} value={s.camera_id}>{s.name} · {s.camera_id}</option>)}
        </Select>
        <Configuration key={(current?.revision ?? "new")+reset} discard={()=>setReset(n=>n+1)} current={current} inventory={data} select={select}/>
      </>}
  </Card>;
}

function Configuration({current, inventory, select, discard}: {discard:()=>void; current?: Source; inventory: Inventory; select:(id:string)=>void}) {
  const router = useRouter();
  const cache = useQueryClient();
  const [id,setId] = useState(current?.camera_id ?? "");
  const [name,setName] = useState(current?.name ?? "");
  const [interval,setIntervalSeconds] = useState(current?.interval ?? 12);
  const [count,setCount] = useState(current?.confirmation_frames ?? 3);
  const [loop,setLoop] = useState(current?.loop ?? true);
  const [kind,setKind] = useState<Source["kind"]>(current?.kind ?? "replay");
  const [url,setUrl] = useState("");
  const replay = kind==="replay";
  const [file,setFile] = useState<File>();
  const [layout,setLayout] = useState<Parking>();
  const [preview,setPreview] = useState<Schema["Tested"]>();
  const [busy,setBusy] = useState(false);
  const [error,setError] = useState("");
  const dirty = !!preview || !!file || !!url || (!!current && (current.name!==name ||
    current.interval!==interval || current.confirmation_frames!==count || current.loop!==loop));
  const active = !!current && inventory.active === id;
  const status = useQuery({queryKey:["source-status",id],enabled:!!current,refetchInterval:3000,
    queryFn:({signal})=>get("/api/v1/cameras/{id}/status",{id,signal})});
  const s = status.isError ? undefined : status.data;

  async function run(fn:()=>Promise<void>) {
    setBusy(true);
    setError("");
    try { await fn(); }
    catch (e) { setError(e instanceof Error ? e.message : "Operation failed"); }
    finally { setBusy(false); }
  }

  async function probe() {
    setPreview(undefined);
    const input = !replay && url ? {camera_url:url} : file ? {upload_id:(await videoApi.preview(file,AbortSignal.timeout(185000))
      .catch(e=>{throw Error(failure(e));})).upload_id} : {existing:id};
    const tested = await request<Schema["Tested"]>("/test",{kind,...input});
    setLayout(undefined);
    if (current && !file && !url && current.width===tested.width && current.height===tested.height) {
      const spaces = await get("/api/v1/cameras/{id}/spaces",{id});
      setLayout({camera_id:id,resolution:{width:tested.width,height:tested.height},
        rois:spaces.filter(s=>s.active).map(s=>({id:s.roi_id,points:s.polygon}))});
    }
    setPreview(tested);
  }

  async function save(rois:string) {
    await request<Source>("",{camera_id:id,name:name.trim(),interval,confirmation_frames:count,
      loop:replay && loop,ticket:preview?.ticket,rois,revision:current?.revision});
    await cache.invalidateQueries();
    select(id);
  }

  function command(action:"start"|"stop"|"restart") {
    if (active && !window.confirm(action+" monitoring for "+id+"?")) return;
    void run(async()=>{
      await request("/"+id+"/"+action,{});
      await cache.invalidateQueries({queryKey:["sources"]});
      if (action!=="stop") router.push("/live?camera="+encodeURIComponent(id));
    });
  }

  return <>
    <div className="settings-actions">
      <strong>Worker Status · {inventory.phase} {inventory.active}</strong>
      {inventory.busy && !inventory.active && <span>Vision analysis in progress</span>}
      {current && <>
        <span>{current.width} × {current.height} · {s?.worker_status ?? "Unknown"} · {s?.heartbeat_stale ? "Stale" : s?.camera_status ?? "Unknown"}</span>
        <span>Heartbeat · {s?.last_heartbeat ? utc(s.last_heartbeat) : "—"}</span>
        <span>Last Observation · {s?.observation_at ? utc(s.observation_at) : "—"}</span>
        <span>Last Error · {s?.last_error ?? "—"}</span>
        <Button disabled={busy || dirty || inventory.busy || !!inventory.active} onClick={()=>command("start")}>Start Monitoring</Button>
        <Button disabled={busy || !active || inventory.phase==="stopping"} onClick={()=>command("stop")}>Stop Monitoring</Button>
        <Button disabled={busy || !active || inventory.phase!=="running"} onClick={()=>command("restart")}>Restart Monitoring</Button>
      </>}
    </div>
    <fieldset className="source-fields" disabled={active || busy}>
      <label>Camera ID<input disabled={!!current} maxLength={48} value={id} onChange={e=>setId(e.target.value)}/></label>
      <label>Camera Name<input maxLength={80} value={name} onChange={e=>setName(e.target.value)}/></label>
      <Select label="Source Type" value={kind} disabled={!!current} onChange={e=>{
        setKind(e.target.value as Source["kind"]);setPreview(undefined);setFile(undefined);setUrl("");
      }}>
        <option value="replay">Recorded Video Replay</option>
        <option value="ip">Live IP Camera</option>
        <option value="phone">Live Smartphone Stream</option>
      </Select>
      {replay ?
      <label>Video Upload<input type="file" accept=".mp4,.avi" onChange={e=>{setFile(e.target.files?.[0]);setPreview(undefined);}}/></label> :
        <label>Camera Stream URL<input type="url" autoComplete="off" placeholder={current?"Keep saved endpoint":"http://192.168.1.20:8080/video"}
          value={url} onChange={e=>{setUrl(e.target.value);setPreview(undefined);}}/></label>}
      <label>Analysis Interval (1–20 seconds)<input type="number" min="1" max="20" value={interval || ""} onChange={e=>setIntervalSeconds(Number(e.target.value))}/></label>
      <Select label="Temporal Stabilization" value={count} onChange={e=>setCount(Number(e.target.value))}>
        <option value="1">Instant Detection · 1</option><option value="2">Balanced · 2</option><option value="3">Stable · 3</option>
      </Select>
      {replay && <label><input type="checkbox" checked={loop} onChange={e=>setLoop(e.target.checked)}/> Loop Playback</label>}
      <Button disabled={replay ? !file && !current : !inventory.network_enabled || (!url && !current) || /[@?#]/.test(url)} onClick={()=>run(probe)}>Test Connection & Preview</Button>
    </fieldset>
    <p>Camera ID must start with a letter or digit. Use letters, digits, underscores or hyphens only.</p>
    <p>{replay ? "Recorded playback adds observations on every loop." :
      inventory.network_enabled ? "Approved LAN JPEG/MJPEG URLs only. RTSP requires a local MJPEG relay. Never enter credentials or tokens." :
      "Network cameras disabled. Configure the API allowlist first."} Test the source and save regions before starting. Start uses the saved configuration.</p>
    {dirty && current && !active && <div className="settings-actions">
      <p>Unsaved changes. Preview and save to enable monitoring.</p>
      <Button disabled={busy} onClick={discard}>Discard changes</Button>
    </div>}
    {busy && <p role="status">Processing…</p>}
    {error && <p role="alert">{error}</p>}
    {preview && !active && <strong>Preview · {preview.width} × {preview.height} · Verify framing and regions</strong>}
    {preview && !active && <ParkingEditor key={preview.ticket} layout={layout} busy={busy} photo={{...preview,src:preview.first_frame}}>
      {(rois,ready)=><Button disabled={!ready || busy || !name.trim() || !/^[A-Za-z0-9][A-Za-z0-9_-]{0,47}$/.test(id) ||
        !Number.isInteger(interval) || interval<1 || interval>20} onClick={()=>run(()=>save(rois))}>Save Source</Button>}
    </ParkingEditor>}
  </>;
}
