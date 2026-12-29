// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";
import { Button, DataTable, EmptyState, ErrorState, LoadingSkeleton, MetricCard, Select, StatusBadge } from "@/components/ui/primitives";

afterEach(cleanup);

it("distinguishes zero from an unavailable metric", () => {
  render(<><MetricCard label="A" value={0} /><MetricCard label="B" value={null} /></>);
  expect(screen.getByText("0")).toBeVisible();
  expect(screen.getByText("—")).toBeVisible();
});

it.each(["free", "occupied", "unknown", "unobserved", "offline", "disabled", "error", "stale", "fresh"] as const)(
  "labels %s with visible text", state => {
    render(<StatusBadge state={state} />);
    expect(screen.getByText(state)).toBeVisible();
  });

it("exposes loading, empty and error states", () => {
  render(<><LoadingSkeleton /><EmptyState title="Empty" /><ErrorState title="Failed" /></>);
  expect(screen.getByRole("status")).toHaveTextContent("Loading");
  expect(screen.getByRole("heading", { name: "Empty" })).toBeVisible();
  expect(screen.getByRole("alert")).toHaveTextContent("Failed");
});

it("uses native disabled controls and names the scrollable table", () => {
  render(<><Button disabled>Apply</Button><Select disabled label="Choose" /><DataTable title="Results" /></>);
  expect(screen.getByRole("button")).toBeDisabled();
  expect(screen.getByLabelText("Choose")).toBeDisabled();
  expect(screen.getByRole("table", { name: "Results" })).toBeVisible();
});
