import { expect, it } from "vitest";
import { compatible, fileError, nextId, pixel, validPolygon } from "@/features/image-analysis/geometry";

const size = { width: 1280, height: 720 };
const region = { id: "A01", points: [[0,0],[40,10],[10,30]] };
it("maps a scaled view to bounded source pixels", () => {
  const rect = { left: 30, top: 10, width: 320, height: 180 };
  expect(pixel(190,100,rect,size)).toEqual([640,360]);
  expect(pixel(350,190,rect,size)).toEqual([1279,719]);
});
it("checks file size, extension and MIME", () => {
  expect(fileError(new File(["a"], "x.JPG", { type: "image/jpeg" }))).toBeUndefined();
  expect(fileError(new File([], "x.png", { type: "image/png" }))).toBeTruthy();
  expect(fileError(new File(["a"], "x.gif", { type: "image/png" }))).toBeTruthy();
  expect(fileError(new File(["a"], "x.png", { type: "text/plain" }))).toBeTruthy();
  expect(fileError({ name:"x.png", type:"image/png", size: 10485761 } as File)).toBeTruthy();
});
it("preserves unique IDs and exact resolution", () => {
  const doc = { camera_id:"test", resolution:size, rois:[region] };
  expect(compatible(doc,size)).toBe(true);
  expect(compatible(doc,{ ...size, width: 1279 })).toBe(false);
  expect(compatible({ ...doc, rois:[region,region] },size)).toBe(false);
  expect(nextId([region])).toBe("A02");
});
it("rejects crossings, degenerate shapes and out-of-frame coordinates", () => {
  for (const points of [[], [[0,0],[1,1],[2,2]], [[0,0],[10,10],[0,9],[9,0]],
    [[0,0],[0,5],[1280,5]], [[1,1],[1,1],[5,2]], [[0,0],[1,5],[NaN,1]]])
    expect(validPolygon(points,size)).toBe(false);
});
