import { useState } from "react";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ChartContainer, DataTable, Select } from "@/components/ui/primitives";
import { display, labels, lowerWins, names, performance, quality, ranked, type Metric, type Result } from "./model";

export function Comparison({ results, cpu = false }: { results: Result[]; cpu?: boolean }) {
  const [metric, setMetric] = useState<Metric>(cpu ? "latency_mean_ms" : "macro_f1");
  const choices = Object.keys(cpu ? performance : quality) as Metric[];
  const rows = ranked(results, metric).map(({ candidate, metrics }, i) => ({
    model: names[candidate], value: metrics[metric], fill: i ? "#477A9C" : "var(--cyan)",
  }));
  return <div className="bm-compare">
    <ChartContainer title={cpu ? "Inference Performance" : "Model Performance Comparison"}>
      <Select label={cpu ? "CPU metric" : "Classification metric"} value={metric}
        onChange={e => setMetric(e.target.value as Metric)}>
        {choices.map(key => <option key={key} value={key}>{labels[key]}</option>)}
      </Select>
      <div className="bm-bars">
        <ResponsiveContainer width="100%" height="100%" minWidth={0}>
          <BarChart accessibilityLayer title={labels[metric]} data={rows} layout="vertical" margin={{right: 88}}>
            <XAxis type="number" domain={[0,cpu ? "dataMax" : 1]} hide />
            <YAxis type="category" dataKey="model" width={92} tickLine={false} axisLine={false} stroke="var(--text)" fontSize={12} />
            <Tooltip cursor={false} contentStyle={{ background:"var(--rail)",border:"var(--line)",borderRadius:10 }}
              itemStyle={{color:"var(--cyan)"}} formatter={value => display(metric, Number(value))} />
            <Bar dataKey="value" name={labels[metric]} isAnimationActive={false} barSize={18} radius={5}
              background={{fill:"var(--border)",radius:5}}
              label={{position:"right",fill:"var(--text)",fontSize:12,formatter:v=>display(metric,Number(v))}} />
          </BarChart>
        </ResponsiveContainer>
      </div>
      <div className="bm-leader"><strong>Best · {rows[0].model}</strong> {lowerWins(metric) ? "Lower" : "Higher"} is better</div>
    </ChartContainer>
  </div>;
}

export function Details({ results }: { results: Result[] }) {
  return <DataTable title="Detailed Metrics">
    <thead><tr><th scope="col">Metric</th>{results.map(r=><th scope="col" key={r.candidate}>{names[r.candidate]}</th>)}</tr></thead>
    <tbody>
      {(Object.keys(labels) as Metric[]).map(key => {
        const best = ranked(results,key)[0].metrics[key];
        return <tr key={key}><th scope="row">{labels[key]}</th>{results.map(r =>
          <td key={r.candidate} className={best === r.metrics[key] ? "bm-best" : ""}>
            {display(key,r.metrics[key])}{best === r.metrics[key] && <small>Best</small>}
          </td>)}</tr>;
      })}
      <tr><th scope="row">Peak Memory</th>{results.map(({candidate,metrics:m}) =>
        <td key={candidate}>{m.peak_memory_mb == null ? "Not measured" : m.peak_memory_mb + " MB"}</td>)}</tr>
      <tr><th scope="row">Frozen threshold</th>{results.map(r=><td key={r.candidate}>{String(r.threshold)}</td>)}</tr>
    </tbody>
  </DataTable>;
}
