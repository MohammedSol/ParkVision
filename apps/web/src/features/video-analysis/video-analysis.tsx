"use client";

import { useEffect, useRef, useState } from "react";
import { Film, ScanSearch, Upload, ChartLine, Pentagon } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { Button, Card, PageHeader, Select } from "@/components/ui/primitives";
import { ParkingEditor } from "@/features/image-analysis/parking-editor";
import { ApiError, videoApi } from "@/lib/api/client";
import { failure, type Job, type Preview, type Result } from "./model";
import { Report } from "./report";
import "./video.css";

type Recording = { file: File; preview: Preview; src: string };
const active = (job?: Job) => job?.state === "PENDING" || job?.state === "PROCESSING";

export function VideoAnalysis({ maxMB, maxSeconds }: { maxMB: number; maxSeconds: number }) {
  const input = useRef<HTMLInputElement>(null);
  const upload = useRef<AbortController | null>(null);
  const [recording, setRecording] = useState<Recording>();
  const [warning, setWarning] = useState("");
  const [drag, setDrag] = useState(false);
  const [loading, setLoading] = useState(false);
  const [starting, setStarting] = useState(false);
  const [submitted, setJob] = useState<Job>();
  const [confirmationFrames,setConfirmationFrames] = useState(3);
  const [sampling, setSampling] = useState<Result["sampling"]>("1");
  const [cancelling, setCancelling] = useState(false);
  const [playable, setPlayable] = useState(false);
  const [configuration, setConfiguration] = useState("");

  useEffect(() => () => { if (recording) URL.revokeObjectURL(recording.src); }, [recording]);
  useEffect(() => () => upload.current?.abort(), []);
  // A new tab has no local recording. Resolve the active job once, never
  // silently switch the cancellation target to a later job.
  const current = useQuery({
    queryKey: ["active-video"],
    enabled: !recording && typeof window !== "undefined" && window.location.hash === "#active",
    queryFn: ({signal}) => videoApi.active(signal),
    staleTime: Infinity, gcTime: 0, retry: false, refetchOnWindowFocus: false,
  });
  const job = recording ? submitted : current.data ?? undefined;

  const status = useQuery({
    queryKey: ["video-status",job?.job_id],
    queryFn: ({signal}) => videoApi.status(job!.job_id,signal),
    enabled: !!job, gcTime: 0,
    refetchInterval: q => q.state.error || !active(q.state.data ?? job) ? false : 1500,
  });
  const state = status.data ?? job;
  const expired = status.error instanceof ApiError && status.error.status === 404;
  const busy = loading || starting || current.isFetching || (active(state) && !expired);
  const result = useQuery({
    queryKey: ["video-results",job?.job_id],
    queryFn: ({signal}) => videoApi.results(job!.job_id,signal),
    enabled: !!recording && state?.state === "COMPLETED", staleTime: Infinity, gcTime: 0,
  });

  async function select(file?: File) {
    if (!file || busy) return;
    if (!/\.(mp4|avi)$/i.test(file.name) || !file.size || file.size > maxMB*1024**2)
      return setWarning("Choose a non-empty MP4 or AVI up to "+maxMB+" MiB.");
    setLoading(true);
    setWarning("");
    const ctrl = new AbortController();
    upload.current = ctrl;
    try {
      const preview = await videoApi.preview(file,ctrl.signal);
      setJob(undefined);
      setRecording({ file, preview, src: URL.createObjectURL(file) });
      setPlayable(true);
    } catch (error) {
      if (!ctrl.signal.aborted) setWarning(failure(error));
    } finally { setLoading(false); }
  }

  async function start(rois: string) {
    if (busy || !recording) return;
    setStarting(true);
    setWarning("");
    setCancelling(false);
    setJob(undefined);
    try {
      setConfiguration(rois);
      setJob(await videoApi.start({upload_id:recording.preview.upload_id,rois,sampling,confirmation_frames:confirmationFrames}));
    } catch (err) { setWarning(failure(err)); }
    finally { setStarting(false); }
  }

  async function cancel() {
    if (!job) return;
    setCancelling(true);
    try { await videoApi.cancel(job.job_id); await status.refetch(); }
    catch (err) { setWarning(failure(err)); setCancelling(false); }
  }

  const meta = recording?.preview;
  return <div className="ia va">
    <PageHeader title="Video Analysis"><p>Measure occupancy over a recording without changing live history.</p></PageHeader>
    {!recording && current.error && <p role="alert">Cannot retrieve the active video. Cancel it in the original tab or wait for it to finish.</p>}
    {!recording && current.data === null && <p role="status">No video is processing. You can retry Image Analysis.</p>}
    {!recording && state && <Card id="active" className="ia-row">
      {status.error ? <p role="alert">{failure(status.error)}</p> :
        active(state) ? <>
          <p role="status">Video Analysis is running. {state.processed} frames processed.</p>
          <Button disabled={cancelling} onClick={cancel}>{cancelling ? "Cancelling…" : "Cancel video analysis"}</Button>
        </> : <p role="status">Video Analysis ended ({state.state}). You can retry Image Analysis.</p>}
    </Card>}
    <input hidden ref={input} type="file" accept=".mp4,.avi" aria-label="Parking video"
      onChange={e => { void select(e.target.files?.[0]); e.target.value=""; }}/>
    <Card className="ia-upload" data-drag={drag}
      onDragOver={e => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)}
      onDrop={e => { e.preventDefault(); setDrag(false); void select(e.dataTransfer.files[0]); }}>
      <div className="ia-row">
        <span className="tile-icon"><Film/></span>
        <div className="ia-grow"><h2>{recording?.file.name ?? "Drop a parking video here"}</h2>
          <p>{meta && recording ? `${(recording.file.size/1048576).toFixed(2)} MiB · ${meta.width} × ${meta.height} · ${meta.duration.toFixed(2)} s · ${meta.fps.toFixed(2)} FPS · ${meta.frames} frames` :
            `MP4 or AVI · Up to ${maxMB} MiB and ${maxSeconds} seconds`}</p></div>
        <Button disabled={busy} onClick={() => input.current?.click()}><Upload size={17}/>{recording ? "Replace video" : "Choose video"}</Button>
        {loading && <button onClick={() => upload.current?.abort()}>Cancel upload</button>}
        {recording && <button disabled={busy} onClick={() => { setRecording(undefined); setJob(undefined); setWarning(""); }}>Remove</button>}
      </div>
      {loading && <p role="status">Uploading and reading first frame…</p>}
      {warning && <p role="alert">{warning}</p>}
    </Card>
    {recording && meta ? <>
      {playable ? <details><summary>Preview original recording</summary>
        <video key={meta.upload_id} controls preload="metadata" src={recording.src} onError={() => setPlayable(false)}/></details>
        : <p>Original codec unavailable in this browser. Use the decoded first frame below.</p>}
      <ParkingEditor key={meta.upload_id} photo={{...meta,src:meta.first_frame}} busy={busy}>
        {(payload,ready) => <>
          <Card className="ia-row">
            <Select label="Analysis frequency" value={sampling} disabled={busy}
              onChange={e => {setSampling(e.target.value as Result["sampling"]); setJob(undefined);}}>
              {["0.5","1","2","all"].map(v => <option key={v} value={v}>{v==="all" ? "All frames" : v+" FPS"}</option>)}
            </Select>
            <Select label="Temporal stabilization" value={confirmationFrames} disabled={busy}
              onChange={e => {setConfirmationFrames(Number(e.target.value)); setJob(undefined);}}>
              <option value={1}>Instant detection</option>
              <option value={2}>Balanced</option>
              <option value={3}>Stable</option>
            </Select>
            <div className="ia-grow va-guidance">
              <p aria-live="polite">{confirmationFrames===1 ? "Each observation takes effect immediately." :
                "Changes require "+confirmationFrames+" consecutive observations."}</p>
              <p>Use <strong>Instant detection</strong> for time-lapse videos or rapid changes.</p>
              {sampling==="all" && <p>All frames can take a long time on CPU.</p>}
            </div>
            <Button disabled={!ready || busy} onClick={() => start(payload)}><ScanSearch size={18}/>Analyze Video</Button>
          </Card>
          {starting && <p role="status">Submitting job…</p>}
          {status.error && <Card role="alert">{failure(status.error)} <button onClick={() => status.refetch()}>Retry status</button></Card>}
          {state && active(state) && !expired && <Card className="va-progress">
            <div className="ia-row"><h3 className="ia-grow">{state.state} · {state.total ? state.processed+" / "+state.total+" frames" : "Indexing timestamps"}</h3>
              <button disabled={cancelling} onClick={cancel}>{cancelling ? "Cancelling…" : "Cancel"}</button></div>
            <progress aria-label="Frames analyzed" value={state.total ? state.processed : undefined} max={state.total ?? 1}/>
            <p>{state.elapsed.toFixed(1)} s elapsed · {state.remaining == null ? (state.total === state.processed ? "Finalizing MP4" : "Estimating time remaining") : "~"+Math.ceil(state.remaining)+" s remaining"}</p>
          </Card>}
          {state?.state === "FAILED" && <p role="alert">{state.error}</p>}
          {state?.state === "CANCELLED" && <p role="status">Analysis cancelled.</p>}
          {result.isLoading && <p role="status">Loading observations…</p>}
          {result.error && <p role="alert">{failure(result.error)} <button onClick={() => result.refetch()}>Retry results</button></p>}
          {job && result.data && (payload===configuration && ready ?
            <Report key={job.job_id} id={job.job_id} data={result.data}/> :
            <p>Regions changed. Run a new analysis to update the results.</p>)}
        </>}
      </ParkingEditor>
    </> : <div className="ia-intro">
      <Card><Pentagon/><h3>Map the first frame</h3><p>Use existing regions, import JSON or draw parking spaces. The camera must stay fixed.</p></Card>
      <Card><ScanSearch/><h3>Sample the recording</h3><p>Choose a frequency for YOLOv8s. One observation per second is the default.</p></Card>
      <Card><ChartLine/><h3>Review the timeline</h3><p>Inspect changes alongside the annotated video and export measured observations.</p></Card>
    </div>}
  </div>;
}
