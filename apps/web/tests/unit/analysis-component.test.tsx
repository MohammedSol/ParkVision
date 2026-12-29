// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { RunAnalysis } from "@/features/image-analysis/results";

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
it("guards the run button, reports loading and allows retry", async () => {
  let finish!: (r: Response) => void;
  vi.stubGlobal("fetch", () => new Promise<Response>(resolve => { finish = resolve; }));
  const photo = { width:10,height:10,file:new File(["x"],"test.jpg"),src:"blob:sample" };
  const props = { photo,payload:"{}",setBusy:vi.fn() };
  const { rerender } = render(<RunAnalysis {...props} ready={false}/>);
  const button = screen.getByRole("button");
  expect(button).toBeDisabled();
  rerender(<RunAnalysis {...props} ready/>);
  fireEvent.click(button);
  expect(screen.getByRole("status")).toHaveTextContent("Analyzing");
  expect(button).toBeDisabled();
  finish(Response.json({detail:"Invalid polygon"},{status:422}));
  expect(await screen.findByRole("alert")).toHaveTextContent("Invalid polygon");
  expect(button).toBeEnabled();
});
