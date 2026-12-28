import { expect, test } from "@playwright/test";

const url = "/api/parkvision/api/v1/overview";

test("overview matches the isolated Sprint 7 seed and refreshes", async ({ page, request }) => {
  test.skip(!process.env.PARKVISION_SEED_TEST, "Requires a fresh scripts/demo_api.py database");
  const data = await (await request.get(url)).json();
  const totals = data.totals;
  let calls = 0;
  page.on("request", req => { if (req.url().endsWith(url)) calls++; });
  await page.goto("/");
  const metrics = page.getByRole("region", { name: "Parking metrics" });
  await expect(metrics.locator("dd")).toHaveText([
    String(data.camera_count), "—", String(totals.active_spaces), totals.occupancy_ratio * 100 + "%",
    String(totals.free), String(totals.occupied), String(totals.unknown), String(totals.unobserved),
  ]);
  await expect(page.getByText("Includes synthetic data")).toBeVisible();
  await expect(page.locator(".ov-charts svg.recharts-surface")).toHaveCount(2);
  await expect(page.locator("tbody tr")).toHaveCount(data.camera_count);
  await expect(page.locator("tbody tr").first()).toContainText("2026-01-01 10:00:00 UTC");
  await expect(page.locator("tbody tr").last()).toContainText("No observations");
  await expect(page.getByText("Demo parking", { exact: true })).toBeVisible();
  await expect.poll(() => calls, { timeout: 13000 }).toBe(2);
  await page.getByRole("button", { name: "Refresh" }).click();
  await expect.poll(() => calls).toBe(3);
  await page.getByRole("link", { name: "Live Monitoring for CAM-01" }).click();
  await expect(page).toHaveURL(/live\?camera=CAM-01$/);
});

test("loading, error, empty, stale and retained data", async ({ page }) => {
  const empty = { camera_count: 0, enabled_camera_count: 0, cameras: [], totals: {}, is_stale: null };
  let phase = 0;
  let release!: () => void;
  const gate = new Promise<void>(resolve => { release = resolve; });
  await page.route("**" + url, async route => {
    await gate;
    if (phase === 1) return route.fulfill({ json: empty });
    if (phase === 2) return route.fulfill({ json: {
      ...empty, camera_count: 1, is_stale: true,
      totals: { active_spaces: 1, free: 1, occupied: 0, unknown: 0, unobserved: 0, occupancy_ratio: 0 },
      cameras: [{ camera_id: "TEST", enabled: true, timestamp: "2026-01-01T09:00:00Z",
        active_spaces: 1, is_stale: true, occupancy_ratio: 0, pipeline_version: null }],
    } });
    return route.fulfill({ status: 503, json: { detail: "Unavailable" } });
  });
  await page.route("**/cameras/TEST/status", route => route.fulfill({ status: 503 }));
  await page.goto("/", { waitUntil: "domcontentloaded" });
  await expect(page.locator(".skeleton")).toBeVisible();
  release();
  const alert = page.getByRole("main").getByRole("alert");
  await expect(alert).toContainText("API unavailable");
  const refresh = page.getByRole("button", { name: "Refresh" });
  phase = 1;
  await refresh.click();
  await expect(page.getByText("No cameras configured")).toBeVisible();
  phase = 2;
  await refresh.click();
  await expect(page.locator(".ov-info [data-state=stale]")).toBeVisible();
  await expect(page.locator(".ov-info")).toContainText("Partial data");
  await expect(page.locator(".ov-metrics dd").nth(3)).toHaveText("0%");
  phase = 3;
  await refresh.click();
  await expect(alert).toContainText("last saved response");
  await expect(page.locator("tbody [data-state=stale]")).toBeVisible();
});
