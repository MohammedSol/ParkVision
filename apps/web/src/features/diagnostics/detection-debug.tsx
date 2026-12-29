"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ScanSearch } from "lucide-react";
import { Card, DataTable, StatusBadge } from "@/components/ui/primitives";
import { videoApi } from "@/lib/api/client";
import { download } from "../image-analysis/geometry";
import { diagnosticsCSV, phase, type Details, type Playback } from "./model";
import "./debug.css";

const switches = {
  rois:"Show Parking ROIs", boxes:"Show Vehicle Bounding Boxes", confidence:"Show Detection Confidence",
  scores:"Show IoU Scores", raw:"Show Raw Occupancy", final:"Show Stabilized Occupancy", labels:"Show ROI Labels",
};

const colors = { FREE:"var(--free)", OCCUPIED:"var(--occupied)", UNKNOWN:"var(--unknown)" };
const pct = (n:number) => (100*n).toFixed(1)+"%";

function exportCSV(d:Details) {
  const link = document.createElement("a");
  link.download = "diagnostics-"+d.frame+".csv";
  link.href = URL.createObjectURL(new Blob([diagnosticsCSV(d)],{type:"text/csv;charset=utf-8"}));
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href),1000);
}

export function DetectionDebug({ details, image, video }: { details?:Details; image?:string; video?:Playback }) {
  const [open,setOpen] = useState(false);
  const [selected,select] = useState("");
  const [show,setShow] = useState({rois:true,boxes:true,confidence:false,scores:false,raw:false,final:true,labels:true});
  const query = useQuery({
    queryKey:["detection",video?.id,video?.frame],
    queryFn:({signal}) => videoApi.diagnostics(video!.id,video!.frame,signal),
    enabled: open && !!video, staleTime:Infinity, gcTime:5000,
  });
  const d:Details | undefined = details ?? query.data;
  const match = d?.regions.find(r=>r.roi_id===selected);
  const font = d ? Math.max(9, Math.min(d.width/62,d.height/29)) : 12;
  return <Card className="debug">
    <button aria-expanded={open} aria-pressed={open} onClick={() => setOpen(!open)}>
      <ScanSearch size={17}/>Detection Debug Mode
    </button>
    {open && <>
      <div className="ia-row">
        <h3 className="ia-grow">Detection Diagnostics</h3>
        {video && <span className="eyebrow">{phase(video)} · Observation {video.observedAt.toFixed(3)} s · Frame {video.frame}</span>}
      </div>
      {query.isError && <p role="alert">Observation unavailable or expired. <button onClick={()=>query.refetch()}>Retry</button></p>}
      {!d && !query.isError && <p role="status">Reading observation…</p>}
      {d && <>
        <dl>{[
          ["Detected Vehicles",d.vehicles.length],
          ["Detection Confidence Threshold",pct(d.confidence_threshold)],
          ["IoU Occupancy Threshold",d.iou_threshold],
          ["Raw Occupied Spaces",d.regions.filter(r=>r.raw==="OCCUPIED").length],
          ["Stabilized Occupied Spaces",d.regions.filter(r=>r.final==="OCCUPIED").length],
          ["Inference Time",d.inference_ms.toFixed(1)+" ms"],
        ].map(([label,value])=><div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
        <div className="debug-options">{(Object.keys(switches) as (keyof typeof switches)[]).map(k =>
          <label key={k}><input type="checkbox" checked={show[k]} onChange={()=>setShow(prev=>({...prev,[k]:!prev[k]}))}/>{switches[k]}</label>)}</div>
        <p>{video ? <><strong>{d.stabilization_mode}</strong> &middot; {d.confirmation_frames===1 ?
          "One observation. Raw decisions take effect immediately." :
          "Changes require "+d.confirmation_frames+" consecutive observations."} Overlay on the last analyzed frame. Held frames reuse that observation.</> :
          "Single image. Raw and final states use one observation."} Cyan boxes show detections. Raw states use dashed lines and final states use solid lines.</p>
        <svg viewBox={`0 0 ${d.width} ${d.height}`} role="img" aria-label="Vehicle and parking diagnostics">
          <image width={d.width} height={d.height} href={image ?? d.preview ?? undefined}/>
          {d.vehicles.map(v=>{
            const [x,y,x2,y2]=v.box;
            const focus=v.id===match?.vehicle_id;
            return <g key={v.id} opacity={match && !focus ? .25 : 1}>
              {show.boxes && <rect x={x} y={y} width={x2-x} height={y2-y} fill="none" stroke="var(--cyan)" strokeWidth={focus?3:1.5}/>}
              {show.confidence && (!match || focus) && <text x={x} y={Math.max(font,y-3)} fontSize={font}>#{v.id} {pct(v.confidence)}</text>}
            </g>;
          })}
          {d.regions.map(r=>{
            const points=r.points.map(p=>p.join(",")).join(" ");
            const [x,y]=[0,1].map(i=>r.points.reduce((n,p)=>n+p[i],0)/r.points.length);
            const label=[show.labels?r.roi_id:"",show.scores?r.max_iou.toFixed(3):""].filter(Boolean);
            return <g key={r.roi_id} opacity={match && match!==r ? .28 : 1} onClick={()=>select(match===r?"":r.roi_id)}>
              {show.rois && <polygon points={points} stroke={show.final ? colors[r.final] : "var(--muted)"}
                fill={match===r?"#ffffff32":"transparent"} strokeWidth={show.raw && show.final ? 4 : match===r?3:1.7}/>}
              {show.rois && show.raw && <polygon points={points} stroke={colors[r.raw]} strokeWidth={2.5}
                strokeDasharray="5 4" fill="none"/>}
              {(!match || match===r) && label.map((s,i)=><text key={i} x={x} y={y+font*(i-(label.length-1)/2)}
                textAnchor="middle" dominantBaseline="central" fontSize={font}>{s}</text>)}
            </g>;
          })}
        </svg>
        <p>Select a space to isolate its best match. Vehicle IDs are local to this observation. IoU is geometric overlap, independent of detection confidence.</p>
        <div className="ia-row">
          <button onClick={()=>{const data={...d}; delete data.preview; download("diagnostics-"+d.frame,data);}}>Export Diagnostics JSON</button>
          <button onClick={()=>exportCSV(d)}>Export Diagnostics CSV</button>
          {match && <button onClick={()=>select("")}>Clear selection</button>}
        </div>
        <DataTable title="ROI diagnostics"><thead><tr>
          {["ROI ID","Max IoU","Vehicle Class","Detection Confidence","Raw State","Final State"].map(s=><th key={s}>{s}</th>)}
        </tr></thead><tbody>{d.regions.map(r=>{
          const v=r.vehicle_id ? d.vehicles[r.vehicle_id-1] : undefined;
          return <tr key={r.roi_id}><td><button aria-pressed={match===r} onClick={()=>select(match===r?"":r.roi_id)}>{r.roi_id}</button></td>
            <td>{r.max_iou.toFixed(5)}</td><td>{v ? "#"+v.id+" "+v.label : "—"}</td><td>{v?pct(v.confidence):"—"}</td>
            <td><StatusBadge state={r.raw==="FREE"?"free":"occupied"}/></td>
            <td><StatusBadge state={r.final==="UNKNOWN"?"unknown":r.final==="FREE"?"free":"occupied"}/></td></tr>;
        })}</tbody></DataTable>
      </>}
    </>}
  </Card>;
}
