import { expect, it } from "vitest";
import { chartRows, extremes, hour, preset, provenance, validRange, type Analytics, type Period } from "@/features/analytics/model";

it.each([1,7,30])("uses exactly %i UTC days", days => {
  const range = preset(days, Date.parse("2026-03-30T03:15:30Z"));
  expect(Date.parse(range.end+"Z")-Date.parse(range.start+"Z")).toBe(days*24*hour);
  expect(validRange(range)).toBe(true);
});
it.each(["", "2026-02-30T00:00", "2026-01-01T00:00", "2025-01-01T00:00"])("rejects invalid end %s", end => {
  expect(validRange({start:"2026-01-01T00:00",end})).toBe(false);
});
const periods = [0,1,2,5].map((h,i) => ({
  bucket_start: new Date(h*hour).toISOString(), average_occupancy: [0,null,.5,.9][i],
  maximum: 1, high_occupancy: i === 3,
})) as Period[];
it("keeps zero, a null snapshot rate and an omitted interval distinct", () => {
  const rows = chartRows({ periods, granularity: "hour" } as Analytics);
  expect(rows.map(r=>r.mean)).toEqual([0,null,.5,null,.9]);
  expect(rows[1].period).toBeDefined();
  expect(rows[3].period).toBeUndefined();
});
it("orders period means independently of observed peaks", () => {
  const { high, low } = extremes(periods);
  expect(high?.average_occupancy).toBe(.9);
  expect(low?.average_occupancy).toBe(0);
  expect(extremes([periods[1]]).high).toBeUndefined();
});
it("labels known pipelines without guessing unknown sources", () => {
  expect(provenance("fixture-v1")).toBe("Synthetic fixture");
  expect(provenance("mock-v1")).toBe("Synthetic mock");
  expect(provenance("yolov8s-iou-v1-temporal3")).toContain("Non-synthetic");
  expect(provenance("unclassified")).toBe("Not reported");
});
