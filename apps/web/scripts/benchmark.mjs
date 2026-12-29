import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { isBenchmark } from "../src/features/benchmark/model.ts";

const source = new URL("../../../docs/sprint-reports/sprint-06/benchmark.json", import.meta.url);
const target = new URL("../src/generated/benchmark.v1.json", import.meta.url);
const mode = process.argv[2];
const standalone = mode === "build" && process.env.PARKVISION_STANDALONE === "1";
try {
  const bytes = readFileSync(standalone && !existsSync(source) ? target : source);
  if (!isBenchmark(JSON.parse(bytes))) throw Error("Invalid Sprint 6 benchmark structure");
  // The standalone Docker context excludes docs. Pin the audited v1 bytes there too.
  const digest = createHash("sha256").update(bytes).digest("hex");
  if (digest !== "1855de54897581fa2a3962b8e9e188ad15d94a88d8e33900df848175f235cd8d")
    throw Error("Unexpected Sprint 6 source digest. Review scientific changes before updating v1.");
  if (mode === "sync") {
    mkdirSync(new URL(".",target), { recursive: true });
    writeFileSync(target, bytes);
  }
  if (!bytes.equals(readFileSync(target))) throw Error("Generated benchmark differs from source");
  console.log("Sprint 6 benchmark verified:", digest);
} catch (error) {
  console.error("Benchmark unavailable or invalid:", error.message, "Run npm run sync:benchmark from the repository checkout.");
  process.exitCode = 1;
}
