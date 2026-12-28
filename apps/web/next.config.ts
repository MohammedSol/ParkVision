import type { NextConfig } from "next";

const config: NextConfig = {
  outputFileTracingIncludes: { "/benchmark": ["./src/generated/benchmark.v1.json"] },
  output: process.env.PARKVISION_STANDALONE === "1" ? "standalone" : undefined,
};
export default config;
