"use client";

import { useState } from "react";
import { Award, Cpu, Database, TriangleAlert } from "lucide-react";
import { Card, MetricCard, PageHeader } from "@/components/ui/primitives";
import { Comparison, Details } from "./comparison";
import { candidates, count, display, matrix, names, percent, speedup, type Benchmark, type Result, type Split } from "./model";
import "./benchmark.css";

// The train partition is documented only in docs/sprint-reports/sprint-06-benchmark.md.
const trainFrames = 8465;
const classes = ["FREE","OCCUPIED"];
const errors = ["TN","FP","FN","TP"];

function Matrices({ results }: { results: Result[] }) {
  const [normalized, setNormalized] = useState(false);
  return <section className="bm-section">
    <div className="bm-heading">
      <h2>Confusion Matrices</h2>
      <div role="group" aria-label="Matrix format" className="bm-toggle">
        <button aria-pressed={!normalized} onClick={()=>setNormalized(false)}>Counts</button>
        <button aria-pressed={normalized} onClick={()=>setNormalized(true)}>Row %</button>
      </div>
    </div>
    <p>Rows show actual classes. Columns show predictions. Row percentages use each actual class as the denominator.</p>
    <div className="bm-matrices">
      {results.map(({candidate,metrics})=>{
        const values = matrix(metrics, normalized);
        return <Card key={candidate}>
          <table><caption>{names[candidate]}</caption>
            <thead><tr><th>Actual ↓</th>{classes.map(c=><th key={c} scope="col">{c}</th>)}</tr></thead>
            <tbody>{classes.map((label,i)=><tr key={label}>
              <th scope="row">{label}</th>
              {classes.map((c,j)=>{
                const n=i*2+j, v=values[n];
                return <td key={c} data-cell={errors[n]}><small>{errors[n]}</small>
                  {v == null ? "—" : normalized ? percent(v) : count(v)}</td>;
              })}
            </tr>)}</tbody>
          </table>
          <p>{count(metrics.total)} observations</p>
        </Card>;
      })}
    </div>
    <p>TN and TP are correct free and occupied classifications. A false positive (FP) hides a free space.
      A false negative (FN) sends a driver toward an occupied space.</p>
  </section>;
}

export function BenchmarkPage({ data }: { data: Benchmark }) {
  const [split,setSplit] = useState<Split>("test");
  const part = data.splits[split];
  const results = candidates.map(id => part.results.find(r=>r.candidate===id)!);
  const selected = data.selected_model;
  const m = results.find(r=>r.candidate===selected)!.metrics;
  const test = (id: Result["candidate"]) => data.splits.test.results.find(r=>r.candidate===id)!.metrics;
  const y = test(selected), res = test("resnet18");
  return <div className="benchmark">
    <PageHeader title="Model Benchmark"><p>Benchmark Overview · Sprint 6 · Versioned {data.dataset} results</p></PageHeader>
    <div className="bm-heading">
      <h2>{split === "test" ? "Test" : "Validation"} results</h2>
      <div className="bm-toggle" role="group" aria-label="Evaluation split">
        {(["validation","test"] as const).map(key=>
          <button key={key} aria-pressed={split===key} onClick={()=>setSplit(key)}>{key==="test"?"Test":"Validation"}</button>)}
      </div>
    </div>
    <section aria-label="Selected model metrics" className="bm-kpis">
      <Card className="bm-selected"><span><Award size={17}/> Selected Production Model</span><strong>{names[selected]}</strong><p>COCO vehicle detector</p></Card>
      <MetricCard label="Macro-F1" value={percent(m.macro_f1)}><p>Both classes</p></MetricCard>
      <MetricCard label="Balanced Accuracy" value={percent(m.balanced_accuracy)}><p>Mean class recall</p></MetricCard>
      <MetricCard label="Mean CPU latency" value={display("latency_mean_ms",m.latency_mean_ms)}><p>{display("fps",m.fps)} FPS</p></MetricCard>
    </section>
    <Card className="bm-protocol">
      <h2><Database size={19}/> Dataset and Evaluation Protocol</h2>
      <dl>{[["Full images",part.frames],["Space observations",m.total],["FREE",m.true_negatives+m.false_positives],
        ["OCCUPIED",m.true_positives+m.false_negatives]].map(([label,value])=>
          <div key={label}><dt>{label}</dt><dd>{count(Number(value))}</dd></div>)}</dl>
      <p>PKLot was split by date across shared cameras. Train ({count(trainFrames)} full images) was outside evaluation.
        Validation ({count(data.splits.validation.frames)} images) set each threshold by Macro-F1.
        Thresholds were frozen for test ({count(data.splits.test.frames)} images).</p>
      <details><summary>Model roles and checkpoint provenance</summary>
        <p>YOLOv8s uses the maximum vehicle box to parking polygon IoU. Faster R-CNN ResNet50 FPN uses
          Torchvision COCO weights and scores each space by coverage × detection confidence.
          Neither geometric score is a calibrated probability.</p>
        <p>ResNet18 classifies a rectangular crop per space using its OCCUPIED probability.
          A crop is part of a full image. The intended training path used ImageNet and CNRPark+EXT,
          but the checkpoint training corpus is unverified. Training on PKLot is not established.</p>
      </details>
    </Card>
    <div className="bm-comparisons"><Comparison results={results} /><Comparison results={results} cpu /></div>
    <p>OCCUPIED is positive. ROC-AUC measures ranking across thresholds. Accuracy measures correct classifications at the frozen threshold.</p>
    <section className="bm-section">
      <h2>Detailed Metrics</h2>
      <Details results={results}/>
      <p>CPU milliseconds per full image include detection and scoring or all crops and classifications.
        JPEG decoding is excluded. FPS is derived from mean latency. These values do not measure worker or dashboard latency.</p>
    </section>
    <Matrices results={results} />
    <div className="bm-notes">
      <Card><h2><Cpu size={19}/> Model Selection Rationale</h2>
        {split === "test" ? <>
          <p>YOLOv8s led on test Macro-F1 and balanced accuracy. Its CPU throughput was {speedup(res,y)} that of ResNet18
            and {speedup(test("faster_rcnn"),y)} that of Faster R-CNN, supporting the CPU-only deployment.</p>
          <p>ResNet18 had higher OCCUPIED recall ({percent(res.recall)}) and ROC-AUC ({percent(res.roc_auc)}).
            It made {count(y.false_negatives-res.false_negatives)} fewer false negatives, but flagged {count(res.false_positives)} free spaces as occupied versus {count(y.false_positives)} for YOLOv8s.</p>
        </> : <p>ResNet18 led validation on Macro-F1 and accuracy. YOLOv8s had the lowest mean CPU latency.
          The production choice followed test review. Switch to Test to inspect the final trade-off.</p>}
        <p className="bm-risk">False availability risk · YOLOv8s missed {count(m.false_negatives)} occupied spaces
          ({percent(m.false_negative_rate)}) on {split}. High occupied precision does not guarantee reliable free-space recommendations.</p>
      </Card>
      <Card><h2><TriangleAlert size={19}/> Scientific Limitations</h2>
        <ul>
          <li>Mask R-CNN was excluded after the CPU pilot due to excessive computation cost.</li>
          <li>Peak memory was not measured. CPU hardware and background load were not fully documented.</li>
          <li>ResNet18 checkpoint provenance is not fully certified.</li>
          <li>Test results informed the final choice. No independent test confirmed the selection afterward.</li>
          <li>Results depend on PKLot and this protocol. Nearby frames may be correlated. Generalization to a physical IP camera remains unverified.</li>
          <li>CPU FPS does not guarantee native video frame rates.</li>
        </ul>
      </Card>
    </div>
    <p>Source · Sprint 6 final PKLot report and benchmark.json v{data.version} · Static archive</p>
  </div>;
}
