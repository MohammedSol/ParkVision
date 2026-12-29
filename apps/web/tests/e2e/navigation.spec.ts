import { test, expect } from "@playwright/test";

const routes = [
  ["/", "Overview"], ["/live", "Live Monitoring"], ["/image-analysis", "Image Analysis"], ["/video-analysis", "Video Analysis"], ["/analytics", "Analytics"],
  ["/benchmark", "Model Benchmark"], ["/settings", "Parking Settings"],
];

for (const width of [1440, 1024, 768, 390, 320]) {
  test(`workspace navigation at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 820 });
    await page.goto("/");
    const open = page.getByRole("button", { name: "Open navigation" });
    const drawer = page.getByRole("dialog");
    if (width < 960) {
      await open.focus();
      await page.keyboard.press("Enter");
      await expect(drawer).toBeVisible();
      await page.keyboard.press("Escape");
      await expect(open).toBeFocused();
    }
    for (const [path, title] of routes) {
      if (width < 960) await open.click();
      const link = page.getByRole("navigation").getByRole("link", { name: title });
      await link.focus();
      await page.keyboard.press("Enter");
      await expect(page).toHaveURL(url => url.pathname === path);
      await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible();
      await expect(drawer).toBeHidden();
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
      if (width < 960) await open.click();
      await expect(link).toHaveAttribute("aria-current", "page");
      if (width < 960) await page.keyboard.press("Escape");
    }
  });
}
