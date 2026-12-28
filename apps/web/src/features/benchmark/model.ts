export const names = { yolo: "YOLOv8s", resnet18: "ResNet18", faster_rcnn: "Faster R-CNN" };
export type Candidate = keyof typeof names;
export const candidates = Object.keys(names) as Candidate[];
export type Split = "test" | "validation";

export const quality = {
  macro_f1: "Macro-F1", accuracy: "Accuracy", precision: "Precision · OCCUPIED",
  recall: "Recall · OCCUPIED", f1_occupied: "F1 · OCCUPIED", f1_free: "F1 · FREE",
  balanced_accuracy: "Balanced Accuracy", roc_auc: "ROC-AUC",
};
export const performance = {
  latency_mean_ms: "Mean Latency", latency_p50_ms: "P50 Latency",
  latency_p95_ms: "P95 Latency", fps: "FPS",
};
export const labels = { ...quality, ...performance };
export type Metric = keyof typeof labels;
const cells = ["true_negatives","false_positives","false_negatives","true_positives"] as const;
const ratios = [...Object.keys(quality) as (keyof typeof quality)[], "f1", "false_negative_rate"] as const;
type Metrics = Record<Metric | typeof cells[number] | "total" | "false_negative_rate" |
  "unknown_count" | "unknown_rate" | "f1", number> & { peak_memory_mb: number | null };
export type Result = { candidate: Candidate; metrics: Metrics; threshold: number };
export type Benchmark = {
  version: 1; dataset: "PKLot"; selected_model: "yolo"; positive_class: "OCCUPIED";
  latency_unit: "ms/frame"; objective: "macro_f1"; threshold_selection_partition: "validation";
  splits: Record<Split, { frames: number; results: Result[] }>;
};

export function matrix(m: Metrics, normalized = false) {
  const counts = cells.map(key => m[key]);
  return counts.map((value, i) => {
    const start = i < 2 ? 0 : 2;
    const total = counts[start] + counts[start+1];
    return normalized ? (total ? value / total : null) : value;
  });
}

export function isBenchmark(input: unknown): input is Benchmark {
  const b = input as Benchmark | null;
  if (b?.version !== 1 || b.dataset !== "PKLot" || b.selected_model !== "yolo" ||
      b.positive_class !== "OCCUPIED" || b.latency_unit !== "ms/frame" ||
      b.objective !== "macro_f1" || b.threshold_selection_partition !== "validation") return false;
  const thresholds = new Map<Candidate, number>();
  for (const split of ["validation","test"] as const) {
    const part = b.splits?.[split];
    if (!Number.isSafeInteger(part?.frames) || part.frames <= 0 ||
        !Array.isArray(part.results) || part.results.length !== candidates.length) return false;
    let population: number | undefined;
    let occupied: number | undefined;
    for (const id of candidates) {
      const row = part.results.find(r => r?.candidate === id);
      if (!row?.metrics || !Number.isFinite(row.threshold) || row.threshold < 0 || row.threshold > 1 ||
          (split === "test" && thresholds.get(id) !== row.threshold)) return false;
      thresholds.set(id,row.threshold);
      const m = row.metrics;
      if (!ratios.every(k => Number.isFinite(m[k]) && m[k] >= 0 && m[k] <= 1)) return false;
      if (!(Object.keys(performance) as (keyof typeof performance)[]).every(k => Number.isFinite(m[k]) && m[k] > 0)
        || m.latency_p95_ms < m.latency_p50_ms ||
        (m.peak_memory_mb !== null && (!Number.isFinite(m.peak_memory_mb) || m.peak_memory_mb < 0))) return false;
      if (m.unknown_count !== 0 || m.unknown_rate !== 0 || !cells.every(k => Number.isSafeInteger(m[k]) && m[k] >= 0)
        || !Number.isSafeInteger(m.total) || m.total <= 0 || cells.reduce((sum,k) => sum + m[k],0) !== m.total) return false;
      population ??= m.total;
      occupied ??= m.true_positives + m.false_negatives;
      if (population !== m.total || occupied !== m.true_positives + m.false_negatives ||
          !occupied || occupied === population || m.false_negative_rate !== m.false_negatives / occupied) return false;
    }
  }
  return true;
}

export const lowerWins = (key: Metric) => key.startsWith("latency_");
export function ranked(results: Result[], key: Metric) {
  return [...results].sort((a,b) => (a.metrics[key] - b.metrics[key]) * (lowerWins(key) ? 1 : -1));
}
export const count = (n: number) => n.toLocaleString("en-US");
const decimal = new Intl.NumberFormat("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
export const percent = (n: number) => decimal.format(n*100) + "%";
export const display = (key: Metric, value: number) => lowerWins(key) ?
  decimal.format(value) + " ms" : key === "fps" ? decimal.format(value) : percent(value);
export const speedup = (other: Metrics, selected: Metrics) => decimal.format(other.latency_mean_ms / selected.latency_mean_ms) + "×";
