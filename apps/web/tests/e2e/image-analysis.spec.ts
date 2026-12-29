import { test, expect } from "@playwright/test";
import path from "node:path";

test("draw, undo, redraw and remove a space on mobile", async ({ page }) => {
  await page.setViewportSize({width:320,height:720});
  await page.goto("/image-analysis");
  const png = await page.screenshot();
  const picker=page.waitForEvent("filechooser",{timeout:10000});
  await page.getByRole("button",{name:"Choose image"}).click();
  await (await picker).setFiles({name:"test.png", mimeType:"image/png", buffer:png});
  const view = page.locator(".ia-photo svg");
  async function draw() {
    for (const [x,y] of [[20,30],[150,30],[150,130],[20,130]]) await view.click({position:{x,y}});
    await page.getByText("Finish space").click();
  }
  await draw();
  await expect(view.locator("text")).toHaveText("A01");
  await page.getByText("Redraw").click();
  await draw();
  await page.getByText("Delete",{exact:true}).click();
  await expect(view.locator("polygon")).toHaveCount(0);
  await page.getByText("Undo").click();
  await expect(view.locator("polygon")).toHaveCount(1);
  await page.getByText("Reset",{exact:true}).click();
  await expect(page.getByText("Analyze Image")).toBeDisabled();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(320);
  await page.getByText("Remove",{exact:true}).click();
  await expect(page.getByText("Choose image")).toBeVisible();
});

test("PUCPR through the real browser, relay and CPU API", async ({ page }) => {
  test.skip(!process.env.PARKVISION_IMAGE_TEST, "Requires local PUCPR files and enabled vision");
  test.setTimeout(155000);
  const out = process.env.PARKVISION_IMAGE_TEST!;
  await page.setViewportSize({width:1440,height:950});
  await page.goto("/image-analysis");
  const picker=page.waitForEvent("filechooser",{timeout:10000});
  await page.getByRole("button",{name:"Choose image"}).click();
  await (await picker).setFiles("../../.local/image-analysis/original.png");
  await page.getByText("Existing Parking").click();
  await expect(page.locator(".ia-photo polygon")).toHaveCount(3);
  const analyze = page.getByText("Analyze Image",{exact:true});
  await expect(analyze).toBeDisabled();
  await page.getByRole("checkbox").check();
  await expect(analyze).toBeEnabled();
  await page.getByText("Custom Parking").click();
  await page.getByLabel("ROI document").setInputFiles("../../.local/phase92-final/rois.json");
  await expect(page.locator(".ia-photo polygon")).toHaveCount(100);
  await page.screenshot({path:path.join(out,"editor.png"),fullPage:true});
  const done = page.waitForResponse(r => r.url().endsWith("/api/v1/analyze/image"), {timeout:130000});
  await analyze.click();
  expect((await done).status()).toBe(200);
  await expect(page.locator(".ia-metrics dd").first()).toHaveText("100");
  expect((await page.locator(".ia-metrics dd").allTextContents()).slice(0,6)).toEqual(["100","91","9","0","9.0%","72"]);
  await expect(page.locator(".ia tbody tr")).toHaveCount(100);
  await page.getByRole("button",{name:"Original",exact:true}).click();
  await expect(page.getByAltText("Original photo")).toBeVisible();
  await page.getByText("Analyzed",{exact:true}).click();
  await page.getByAltText("Annotated occupancy").evaluate(node => (node as HTMLImageElement).decode());
  for (const width of [1440,320]) {
    await page.setViewportSize({width,height:900});
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
    await page.evaluate(() => window.scrollTo({ top: 0, behavior: "instant" }));
    await page.screenshot({path:path.join(out,"analysis-"+width+".png"),fullPage:true});
  }
  for (const title of ["Annotated JPEG","Export results JSON"]) {
    const file = page.waitForEvent("download");
    await page.getByText(title,{exact:true}).click();
    expect(await (await file).failure()).toBeNull();
  }
  await page.getByRole("button",{name:"Detection Debug Mode"}).click();
  await expect(page.locator(".debug tbody tr")).toHaveCount(100);
  await expect(page.locator(".debug rect")).toHaveCount(72);
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBe(320);
  for (const format of ["JSON","CSV"]) {
    const download=page.waitForEvent("download");
    await page.getByText("Export Diagnostics "+format,{exact:true}).click();
    await (await download).saveAs(path.join(out,"image-debug."+format.toLowerCase()));
  }
  await page.getByRole("button",{name:"Detection Debug Mode"}).click();
  await expect(page.locator(".debug tbody")).toHaveCount(0);
});
