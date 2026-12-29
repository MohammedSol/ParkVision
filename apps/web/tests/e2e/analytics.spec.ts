import { test, expect } from "@playwright/test";

const url = "/analytics?camera=CAM-01&start=2026-01-01T08:00&end=2026-01-01T11:00";
test.beforeEach(() => test.skip(!process.env.PARKVISION_SEED_TEST, "Requires Sprint 7 demo cameras"));

test("UTC boundaries, unavailable rate, empty camera and presets", async ({page}) => {
  await page.goto(url);
  const metrics = page.locator(".an-metrics dd");
  await expect(metrics).toHaveText(["41.67%","50%","33.33%","3","66.67%","2"]);
  await expect(page.locator(".analytics tbody tr").last()).toContainText("—");
  await page.getByLabel("End UTC").fill("2026-01-01T09:00");
  await expect(page.getByText("No calculable occupancy rates")).toBeVisible();
  await expect(metrics).toHaveText(["—","—","—","1","0%","0"]);
  await page.getByLabel("Start UTC").fill("2026-01-01T09:00");
  await expect(page.getByText("Invalid date range")).toBeVisible();
  await page.getByRole("combobox", {name:"Period"}).selectOption("30");
  await page.getByRole("combobox", {name:"Camera"}).selectOption("CAM-02");
  await expect(page.getByText("Empty history")).toBeVisible();
  await page.getByRole("button",{name:"Reset Filters"}).click();
  await expect(page.getByRole("combobox", {name:"Period"})).toHaveValue("7");
  await expect(page.getByRole("combobox", {name:"Camera"})).toHaveValue("CAM-01");
});

test("cancels obsolete filters and retains results when refresh fails", async ({ page }) => {
  let phase = 0;
  let release!: () => void;
  const gate = new Promise<void>(done => { release = done; });
  await page.route("**/CAM-01/analytics?*", async route => {
    if (phase === 0) { await gate; return route.abort(); }
    if (phase === 2) return route.fulfill({ status: 503, json: {detail:"Unavailable"} });
    return route.continue();
  });
  const pending = page.waitForRequest(req=>req.url().includes("CAM-01/analytics?"));
  await page.goto(url, {waitUntil:"domcontentloaded"});
  await pending;
  await expect(page.locator(".analytics .skeleton").first()).toBeVisible();
  const cancelled = page.waitForEvent("requestfailed", req=>req.url().includes("CAM-01/analytics?"));
  phase = 1;
  await page.getByLabel("Granularity").selectOption("day");
  await expect(page.locator("figcaption").filter({hasText:"Daily Occupancy"})).toBeVisible();
  await cancelled;
  release();
  await expect(page.locator(".an-insights")).toContainText("41.67%");
  phase = 2;
  await page.getByRole("button",{name:"Refresh"}).click();
  await expect(page.getByRole("main").getByRole("alert")).toContainText("Partial or cached data");
  await expect(page.locator(".an-metrics dd").first()).toHaveText("41.67%");
});
