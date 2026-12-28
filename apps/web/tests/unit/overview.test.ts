import { expect, it } from "vitest";
import { online, rate, source, utc, type Status, type Camera } from "@/features/overview/model";

const cameras = [{ camera_id: "A" }] as Camera[];
const statuses = (camera_status: Status["camera_status"], heartbeat_stale: boolean | null) =>
  new Map([["A", { camera_status, heartbeat_stale } as Status]]);

it.each([[0,"0%"], [null,"—"], [.5,"50%"], [1,"100%"], [1/3,"33.33%"]] as const)(
  "formats %s as %s", (input, expected) => expect(rate(input)).toBe(expected));

it("counts only confirmed online cameras", () => {
  expect(online(cameras, statuses("ONLINE", false)).value).toBe(1);
  expect(online(cameras, statuses("OFFLINE", true)).value).toBe(0);
  expect(online(cameras, statuses("ONLINE", true)).value).toBeNull();
  expect(online(cameras, statuses(null, null)).value).toBeNull();
  expect(online(cameras).value).toBeNull();
});
it("identifies only documented synthetic pipelines", () => {
  expect(source("mock-v1")).toContain("Synthetic");
  expect(source("synthetic-v1")).toContain("Synthetic");
  expect(source("yolov8s-iou-v1-temporal3")).toBe("Not reported");
});
it("preserves the observation instant in UTC", () => {
  expect(utc("2026-01-01T11:00:00+01:00")).toBe("2026-01-01 10:00:00 UTC");
});
