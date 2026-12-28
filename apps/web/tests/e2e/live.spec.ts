import { test, expect } from "@playwright/test";

test("camera URL, invalid selection and rapid switches", async ({ page }) => {
  test.skip(!process.env.PARKVISION_SEED_TEST, "Requires Sprint 7 demo cameras");
  await page.goto("/live?camera=invalid");
  await expect(page.getByText("Camera not found")).toBeVisible();
  const camera = page.getByRole("combobox");
  await camera.selectOption("CAM-01");
  await camera.selectOption("CAM-02");
  await expect(page).toHaveURL(/camera=CAM-02/);
  await expect(page.getByText("No observations")).toBeVisible();
  await expect(page.locator(".live img")).toHaveCount(0);
  await expect(page.locator(".live-metrics dd")).toHaveText(["0", "—", "—", "—", "—"]);
});

test("monitor suspends when hidden and resumes after reconnect", async ({ page, context }) => {
  test.skip(!process.env.PARKVISION_SEED_TEST, "Requires Sprint 7 demo cameras");
  await page.goto("/live?camera=CAM-01");
  await expect(page.locator(".supervision")).toBeVisible();
  let calls = 0;
  page.on("request", request => { if (request.url().endsWith("/status")) calls++; });
  await page.evaluate(() => {
    Object.defineProperty(document, "hidden", { configurable: true, value: true });
    Object.defineProperty(document, "visibilityState", { configurable: true, value: "hidden" });
    document.dispatchEvent(new Event("visibilitychange", { bubbles: true }));
  });
  await expect(page.getByText("Monitoring paused")).toBeVisible();
  await page.waitForTimeout(3300);
  expect(calls).toBe(0);
  await page.evaluate(() => {
    Reflect.deleteProperty(document, "hidden");
    Reflect.deleteProperty(document, "visibilityState");
    document.dispatchEvent(new Event("visibilitychange", { bubbles: true }));
  });
  await expect(page.locator(".supervision")).toBeVisible();
  await context.setOffline(true);
  await expect(page.getByText("Monitoring paused")).toBeVisible();
  await context.setOffline(false);
  await expect(page.locator(".supervision")).toBeVisible();
  expect(calls).toBeGreaterThanOrEqual(2);
});
