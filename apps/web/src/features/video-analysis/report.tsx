import { useMemo, useState, useRef, useEffect } from "react";
import { CartesianGrid, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { DetectionDebug } from "../diagnostics/detection-debug";
import { Download } from "lucide-react";
import { Card, ChartContainer, MetricCard } from "@/components/ui/primitives";
import { download } from "@/features/image-analysis/geometry";
import { videoApi } from "@/lib/api/client";
import { csv, observationAt, type Result } from "./model";

const percent = (value: number | null) => value == null ? null : (100*value).toFixed(1)+"%";

function saveCsv(data: Result) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([csv(data)], {type:"text/csv;charset=utf-8"}));
  link.download = "observations.csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href),1000);
}

export function Report({ id, data }: { id: string; data: Result }) {
  const [time, setTime] = useState(0);
  const [failed, setFailed] = useState(false);
  const player=useRef<HTMLVideoElement>(null);
  useEffect(() => {
    const el=player.current;
    if (!el?.requestVideoFrameCallback) return;
    let handle:number;
    let previous=-1;
    let lastFrame=-1;
    const update:VideoFrameRequestCallback = (_,meta) => {
      // The encoder emits CFR frames. Browser timestamps may be rounded to microseconds.
      const index=Math.round(meta.mediaTime*data.source_fps);
      const point=observationAt(data.observations,(index+1e-6)/data.source_fps);
      const measured=Math.ceil(point.time*data.source_fps-1e-6);
      if (previous!==point.frame || lastFrame===measured || el.paused) {
        setTime(index/data.source_fps);
      }
      previous=point.frame;
      lastFrame=index;
      handle=el.requestVideoFrameCallback(update);
    };
    handle=el.requestVideoFrameCallback(update);
    return () => el.cancelVideoFrameCallback(handle);
  },[data]);
  const displayed=Math.min(data.source_frames-1, Math.floor(time*data.source_fps+1e-6));
  const point = observationAt(data.observations,(displayed+1e-6)/data.source_fps);
  const plot = useMemo(() => data.observations.map(r => ({
    ...r, occupancy:r.ratio === null ? null : Number((100*r.ratio).toFixed(2)),
  })), [data]);
  const source = videoApi.download(id);
  return <section aria-label="Video results">
    <div className="ia-row">
      <h2 className="ia-grow">Video results</h2>
      <strong>{data.stabilization_mode} ({data.confirmation_frames} {data.confirmation_frames===1 ? "observation" : "observations"})</strong>
      <span className="eyebrow">{data.camera_id} · {data.sampling === "all" ? "All frames" : data.sampling+" FPS"}</span>
    </div>
    <Card>
      <video ref={player} controls playsInline preload="metadata" aria-label="Annotated recording" src={source}
        onTimeUpdate={e => setTime(e.currentTarget.currentTime)}
        onSeeked={e => setTime(e.currentTarget.currentTime)} onError={() => setFailed(true)}/>
      {failed && <p role="alert">Playback unavailable. The result may have expired.</p>}
      <div className="ia-row va-clock">
        <strong>Playback {time.toFixed(2)} s</strong>
        <span>Last observation {point.time.toFixed(3)} s · Frame {point.frame}</span>
      </div>
      <p>Values hold until the next observation. Only analyzed frames contribute to the charts and averages.</p>
    </Card>
    <div className="ia-metrics va-current">
      <MetricCard label="Total Parking Spaces" value={data.total_spaces}/>
      <MetricCard label="Available Spaces" value={point.free}/>
      <MetricCard label="Occupied Spaces" value={point.occupied}/>
      <MetricCard label="Unknown Spaces" value={point.unknown}/>
    </div>
    <DetectionDebug video={{ id, frame:point.frame, time, fps:data.source_fps, frames:data.source_frames, observedAt:point.time }}/>
    <div className="va-plots">
      {[true,false].map(rate => <ChartContainer key={String(rate)} title={rate ? "Occupancy rate (%)" : "Parking spaces"}>
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={plot} margin={{top:8,right:12,bottom:8,left:0}}>
            <CartesianGrid stroke="var(--border)" vertical={false}/>
            <XAxis dataKey="time" type="number" domain={[0,data.duration]} tickCount={5} unit="s" fontSize={11} stroke="var(--muted)"/>
            <YAxis width={36} domain={[0, rate ? 100 : data.total_spaces]} allowDecimals={false} fontSize={11} stroke="var(--muted)"/>
            <Tooltip contentStyle={{background:"var(--rail)",borderColor:"var(--border)"}} labelFormatter={t => t+" s"}/>
            <Legend/>
            <ReferenceLine x={time} stroke="var(--text)" strokeDasharray="4 4"/>
            {(rate ? [["occupancy","Occupancy","cyan"]] : [["free","Free","free"],["occupied","Occupied","occupied"]])
              .map(([key,name,color]) => <Line key={key} dataKey={key} name={name} type="stepAfter"
                isAnimationActive={false} stroke={`var(--${color})`} dot={plot.length<=80} strokeWidth={2}/>)}
          </LineChart>
        </ResponsiveContainer>
      </ChartContainer>)}
    </div>
    <div className="ia-metrics">
      <MetricCard label="Mean occupancy" value={percent(data.mean_ratio)}/>
      <MetricCard label="Minimum occupancy" value={percent(data.min_ratio)}/>
      <MetricCard label="Maximum occupancy" value={percent(data.max_ratio)}/>
      <MetricCard label="Frames analyzed" value={plot.length}/>
      <MetricCard label="Processing time" value={data.processing_seconds.toFixed(2)+" s"}/>
      <MetricCard label="Mean inference" value={data.mean_inference_ms.toFixed(1)+" ms"}/>
    </div>
    <Card className="ia-row">
      <a href={source} download="parking.mp4"><Download size={16}/>Download Annotated Video</a>
      <button onClick={() => download("video-results",data)}>Export Results JSON</button>
      <button onClick={() => saveCsv(data)}>Export Results CSV</button>
    </Card>
  </section>;
}
