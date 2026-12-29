// @vitest-environment jsdom
import "@testing-library/jest-dom/vitest";
import { render } from "@testing-library/react";
import { useQueryClient } from "@tanstack/react-query";
import { expect, it } from "vitest";
import { Providers } from "@/app/providers";
import { BackendStatus } from "@/components/backend-status";

function Probe() {
  const client = useQueryClient();
  expect(client.getDefaultOptions().queries?.refetchIntervalInBackground).toBe(false);
  return <BackendStatus health={{ connected: true, version: "0.1.0" }} />;
}

it("provides QueryClient and preserves the health marker", () => {
  const view = render(<Providers><Probe /></Providers>);
  expect(view.container.querySelector('[data-backend-status="connected"]')).toBeInTheDocument();
  view.unmount();
});
