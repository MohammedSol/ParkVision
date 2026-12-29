import type { components } from "@/generated/openapi";

export type Details = components["schemas"]["Diagnostics"] & {stabilization_mode?:components["schemas"]["VideoDiagnostics"]["stabilization_mode"]};
export type Playback = { id:string; frame:number; time:number; observedAt:number; fps:number; frames:number };

export function phase(v: Playback) {
  const position = Math.min(v.frames-1, Math.floor(v.time*v.fps + 1e-6));
  return position === Math.ceil(v.observedAt*v.fps-1e-6) ? "OBSERVED" : "HELD";
}

function field(value: string | number | null | undefined) {
  if (typeof value !== "string") return value ?? "";
  const escaped = value.replaceAll('"','""');
  return '"'+(/^[\s]*[=+\-@]/.test(escaped) ? "'" : "")+escaped+'"';
}

export function diagnosticsCSV(d: Details) {
  const rows = [["frame","seconds","roi_id","max_iou","vehicle_id","class","confidence","x1","y1","x2","y2",
    "raw","final","confirmation_frames","confidence_threshold","iou_threshold","inference_ms",...(d.stabilization_mode ? ["stabilization_mode"] : [])].join(",")];
  const matched = new Set(d.regions.map(r => r.vehicle_id));
  function append(v?: Details["vehicles"][number], r?: Details["regions"][number]) {
    rows.push([d.frame,d.time,r?.roi_id,r?.max_iou,v?.id,v?.label,v?.confidence,...(v?.box ?? [null,null,null,null]),
      r?.raw,r?.final,d.confirmation_frames,d.confidence_threshold,d.iou_threshold,d.inference_ms,...(d.stabilization_mode ? [d.stabilization_mode] : [])].map(field).join(","));
  }
  for (const region of d.regions) append(region.vehicle_id ? d.vehicles[region.vehicle_id-1] : undefined,region);
  for (const v of d.vehicles) if (!matched.has(v.id)) append(v);
  return rows.join("\r\n");
}
