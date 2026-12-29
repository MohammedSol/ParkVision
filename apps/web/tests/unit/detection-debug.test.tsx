// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { DetectionDebug } from "@/features/diagnostics/detection-debug";
import { type Details, diagnosticsCSV, phase } from "@/features/diagnostics/model";

const details:Details={width:100,height:80,frame:0,confidence_threshold:.05,iou_threshold:.3028182733514817,
  confirmation_frames:3,inference_ms:10,vehicles:[{id:1,box:[10,20,30,50],label:"car",confidence:.8}],
  regions:[{roi_id:"A01",points:[[0,0],[20,30],[10,30]],max_iou:.4,vehicle_id:1,raw:"OCCUPIED",final:"FREE"}]};
afterEach(()=>{cleanup();vi.unstubAllGlobals();});

it("does not infer on toggle, preserves original coordinates and exposes states",()=>{
  const fetcher=vi.fn();
  vi.stubGlobal("fetch",fetcher);
  const {container}=render(<QueryClientProvider client={new QueryClient()}>
    <DetectionDebug details={details} image="blob:sample"/>
  </QueryClientProvider>);
  const toggle=screen.getByText("Detection Debug Mode");
  fireEvent.click(toggle);
  expect(screen.getByText("Detection Diagnostics")).toBeVisible();
  expect(container.querySelector("rect")).toHaveAttribute("x","10");
  expect(container.querySelector("rect")).toHaveAttribute("width","20");
  expect(screen.getByText("#1 car")).toBeVisible();
  fireEvent.click(screen.getByLabelText("Show Vehicle Bounding Boxes"));
  expect(container.querySelector("rect")).toBeNull();
  fireEvent.click(toggle);
  expect(screen.queryByText("Detection Diagnostics")).toBeNull();
  expect(fetcher).not.toHaveBeenCalled();
});

it("distinguishes observed and held output frames including the end",()=>{
  const v={id:"test",frame:30,time:1.001,fps:29.97,frames:189,observedAt:30/29.97};
  expect(phase({...v,time:30/29.97})).toBe("OBSERVED");
  expect(phase({...v,time:1.1})).toBe("HELD");
  expect(phase({...v,time:6.31,observedAt:180/29.97})).toBe("HELD");
});

it("exports association, separate confidence and IoU, states and unmatched boxes",()=>{
  const csv=diagnosticsCSV({...details,vehicles:[...details.vehicles,{...details.vehicles[0],id:2}]});
  expect(csv).toContain('"A01",0.4,1,"car",0.8,10,20,30,50,"OCCUPIED","FREE",3');
  expect(csv).not.toContain("stabilization_mode");
  expect(diagnosticsCSV({...details,stabilization_mode:"Stable"})).toContain('"Stable"');
  expect(csv.split("\r\n")).toHaveLength(3);
});
