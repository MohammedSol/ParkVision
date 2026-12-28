import { readFileSync } from "node:fs";
import { expect, it } from "vitest";
import { candidates, display, isBenchmark, labels, matrix, ranked, speedup, type Metric } from "@/features/benchmark/model";

const raw = readFileSync("../../docs/sprint-reports/sprint-06/benchmark.json");
const data = JSON.parse(raw.toString());
if (!isBenchmark(data)) throw Error("Invalid reference archive");
const test = data.splits.test.results;
const get = (id: string) => test.find(r => r.candidate === id)!.metrics;

it("ships the exact versioned bytes", () => {
  expect(raw.equals(readFileSync("src/generated/benchmark.v1.json"))).toBe(true);
});
it("rejects missing splits, duplicated models, threshold drift and invalid values", () => {
  expect(isBenchmark(null)).toBe(false);
  expect(isBenchmark({ ...data,splits:{} })).toBe(false);
  for (const change of ["duplicate","threshold","score","matrix","memory","latency"]) {
    const copy = structuredClone(data);
    const [a,b] = copy.splits.test.results;
    if (change === "duplicate") a.candidate = b.candidate;
    if (change === "threshold") a.threshold = .5;
    if (change === "score") a.metrics.roc_auc = 1.1;
    if (change === "matrix") a.metrics.true_positives++;
    if (change === "memory") a.metrics.peak_memory_mb = -1;
    if (change === "latency") a.metrics.latency_mean_ms = NaN;
    expect(isBenchmark(copy)).toBe(false);
  }
});
for (const split of ["validation","test"] as const) {
  const part = data.splits[split];
  it(`checks all rankings on ${split}`, () => {
    for (const key of Object.keys(labels) as Metric[]) {
      const sorted = ranked(part.results,key);
      const values = part.results.map(r=>r.metrics[key]);
      expect(sorted[0].metrics[key]).toBe(key.endsWith("_ms") ? Math.min(...values) : Math.max(...values));
    }
  });
  it.each(candidates)(`${split} matrix orientation, counts and row rates for %s`, id => {
    const m = part.results.find(r=>r.candidate === id)!.metrics;
    const cells = matrix(m);
    expect(cells).toEqual([m.true_negatives,m.false_positives,m.false_negatives,m.true_positives]);
    expect(cells.reduce<number>((sum,n)=>sum+n!,0)).toBe(split === "test" ? 110440 : 105506);
    const [tn,fp,fn,tp] = matrix(m,true);
    expect(tn!+fp!).toBeCloseTo(1,12);
    expect(fn!+tp!).toBeCloseTo(1,12);
    expect(tp).toBeCloseTo(m.recall,12);
    expect(fn).toBeCloseTo(m.false_negative_rate,12);
    expect(m.peak_memory_mb).toBeNull();
  });
}
it("uses full precision for CPU throughput ratios", () => {
  expect(speedup(get("resnet18"),get("yolo"))).toBe("2.13×");
  expect(speedup(get("faster_rcnn"),get("yolo"))).toBe("3.80×");
  expect(display("accuracy",get("yolo").accuracy)).toBe("89.80%");
});
