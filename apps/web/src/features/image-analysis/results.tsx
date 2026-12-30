import { DetectionDebug } from "../diagnostics/detection-debug";
import Image from "next/image";
import { useEffect, useRef, useState } from "react";
import { Download, ScanSearch } from "lucide-react";
import { Button, Card, DataTable, MetricCard, StatusBadge } from "@/components/ui/primitives";
import { analyzeImage, ApiError, type Analysis } from "@/lib/api/client";
import { download, type Size } from "./geometry";

type Photo = Size & { file: File; src: string };

function AnalysisError({error: err}: {error: unknown}) {
  if (err instanceof ApiError) {
    if (err.status === 409 && err.visionOwner === "monitoring") return <>
      <p role="alert">Live Monitoring is using the detector. Choose Stop Monitoring in Parking Settings, wait for idle, then retry here.</p>
      <a href="/settings#camera-sources" target="_blank" rel="noopener">Open Parking Settings ↗</a>
    </>;
    if (err.status === 409 && err.visionOwner === "video") return <>
      <p role="alert">Video Analysis is using the detector. Wait for it to finish or cancel the video, then retry here.</p>
      <a href="/video-analysis#active" target="_blank" rel="noopener">Open Video Analysis ↗</a>
    </>;
    if ((err.status === 409 || err.status === 503) && err.visionOwner === "image")
      return <p role="alert">Another image request is in progress. Wait for it to finish, then retry here.</p>;
  }
  return <p role="alert">{message(err)}</p>;
}

function message(err: unknown) {
  if (err instanceof ApiError) {
    if (err.status === 409 && typeof err.detail === "string") return err.detail;
    if (err.status === 503) return "Analysis is busy, disabled or unavailable. Check the vision API and retry.";
    if ([413,415,422].includes(err.status)) return typeof err.detail === "string" ? err.detail : "Check the image and parking regions.";
    if (err.status !== 504) return `Analysis failed (HTTP ${err.status}). Check the API and retry.`;
  }
  return "The server did not respond in time. Check connectivity and retry.";
}

export function RunAnalysis({ photo, payload, ready, setBusy }: {
  photo: Photo; payload: string; ready: boolean; setBusy: (busy: boolean) => void;
}) {
  const [result, setResult] = useState<Analysis>();
  const [original, setOriginal] = useState(false);
  const [error, setError] = useState<unknown>();
  const [running, setRunning] = useState(false);
  const active = useRef<AbortController | null>(null);
  useEffect(() => () => active.current?.abort(), []);

  async function run() {
    const controller = new AbortController();
    active.current = controller;
    setBusy(true);
    setRunning(true);
    setResult(undefined);
    setOriginal(false);
    setError(undefined);
    try {
      setResult(await analyzeImage(photo.file, payload, controller.signal));
    } catch (err) {
      setError(err);
    } finally {
      setRunning(false);
      setBusy(false);
    }
  }

  return <>
    <Card className="ia-row">
      <p className="ia-grow" role="status">{running ? "Analyzing on CPU… The first request loads YOLOv8s." :
        ready ? "Ready for single-image analysis." : "Complete and verify the parking regions to continue."}</p>
      <Button disabled={!ready || running} onClick={run}><ScanSearch size={18}/>Analyze Image</Button>
      {error != null && <AnalysisError error={error}/>}
    </Card>
    {result && <section aria-label="Analysis results">
      <div className="ia-row"><h2 className="ia-grow">Analysis results</h2><span className="eyebrow">{result.camera_id} · {result.pipeline_version}</span></div>
      <div className="ia-metrics">
        <MetricCard label="Total Parking Spaces" value={result.total_count}/>
        <MetricCard label="Available Spaces" value={result.free_count}/>
        <MetricCard label="Occupied Spaces" value={result.occupied_count}/>
        <MetricCard label="Unknown Spaces" value={result.unknown_count}/>
        <MetricCard label="Occupancy Rate" value={result.occupancy_ratio == null ? null : (result.occupancy_ratio*100).toFixed(1)+"%"}/>
        <MetricCard label="Detected Vehicles" value={result.vehicle_count}/>
        <MetricCard label="Inference Time" value={result.inference_ms+" ms"}/>
        <MetricCard label="Processing Time" value={result.processing_ms+" ms"}/>
      </div>
      <Card>
        <div className="ia-row">
          <button aria-pressed={!original} onClick={() => setOriginal(false)}>Analyzed</button>
          <button aria-pressed={original} onClick={() => setOriginal(true)}>Original</button>
          <a download="parking.jpg" href={result.annotated_image}><Download size={16}/>Annotated JPEG</a>
          <button onClick={() => download("analysis",result)}>Export results JSON</button>
        </div>
        <Image unoptimized alt={original ? "Original photo" : "Annotated occupancy"} width={photo.width}
          height={photo.height} src={original ? photo.src : result.annotated_image}/>
        <div className="ia-row"><StatusBadge state="free"/><StatusBadge state="occupied"/><StatusBadge state="unknown"/></div>
      </Card>
      <DetectionDebug image={photo.src} details={result.diagnostics}/>
      <h3>Space results</h3>
      <p>Occupancy uses known spaces only. Maximum IoU measures geometric overlap, not probability. Vehicles outside marked spaces can also be detected.</p>
      <DataTable title="Image occupancy by region">
        <thead><tr><th>Space</th><th>Status</th><th>Maximum IoU</th></tr></thead>
        <tbody>{Object.values(result.states).map(s => <tr key={s.roi_id}>
          <td>{s.roi_id}</td><td><StatusBadge state={s.status.toLowerCase() as "free"|"occupied"|"unknown"}/></td>
          <td>{s.confidence.toFixed(4)}</td></tr>)}</tbody>
      </DataTable>
    </section>}
  </>;
}
