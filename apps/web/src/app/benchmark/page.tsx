import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { BenchmarkPage } from "@/features/benchmark/benchmark";
import { isBenchmark } from "@/features/benchmark/model";
import { ErrorState } from "@/components/ui/primitives";

async function loadArchive() {
  // Keep scientific decimals out of the bundler's JSON transform.
  try {
    const raw = await readFile(join(process.cwd(), "src/generated/benchmark.v1.json"), "utf8");
    const data: unknown = JSON.parse(raw);
    if (isBenchmark(data)) return data;
  } catch (error) {
    console.error("Unable to read Sprint 6 archive", error);
  }
  return null;
}

export default async function Page() {
  const data = await loadArchive();
  return data ? <BenchmarkPage data={data} /> :
    <ErrorState title="Benchmark unavailable">The scientific archive is missing or invalid.</ErrorState>;
}
