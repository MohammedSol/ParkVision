import { expect, test } from "@playwright/test";

test("homepage reports a connected backend", async ({ page }) => {
  await page.goto("/");
  await expect(page).toHaveTitle("ParkVision — Real-Time Parking Occupancy Detection & Analytics");
  await expect(page.locator('[data-backend-status="connected"]')).toBeVisible();
});
