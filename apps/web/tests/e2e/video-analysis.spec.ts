import {test,expect} from "@playwright/test";
import path from "node:path";
import { readFile } from "node:fs/promises";

test("unsupported upload and recovery at 320px", async ({page}) => {
  await page.setViewportSize({width:320,height:720});
  await page.goto("/video-analysis");
  const picker=page.waitForEvent("filechooser",{timeout:10000});
  await page.getByRole("button",{name:"Choose video"}).click();
  await (await picker).setFiles({name:"x.mov",mimeType:"video/quicktime",buffer:Buffer.from("x")});
  await expect(page.getByRole("main").getByRole("alert")).toContainText("MP4 or AVI");
  await expect(page.getByText("Choose video")).toBeEnabled();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(320);
});

test("real PKLot upload, CPU processing, seek, charts and exports",async ({page}) => {
  const dir=process.env.PARKVISION_VIDEO_TEST;
  test.skip(!dir,"Requires PKLot replay and Docker vision");
  test.setTimeout(210000);
  await page.setViewportSize({width:1440,height:980});
  await page.goto("/video-analysis");
  const preview=page.waitForResponse(r=>r.url().endsWith("/video/preview"));
  const picker=page.waitForEvent("filechooser",{timeout:10000});
  await page.getByRole("button",{name:"Choose video"}).click();
  await (await picker).setFiles("../../.local/phase92-final/pklot.avi");
  expect((await preview).status()).toBe(200);
  await expect(page.getByLabel("Analysis frequency")).toHaveValue("1");
  await page.getByLabel("ROI document").setInputFiles("../../.local/phase92-final/rois.json");
  await expect(page.locator(".ia-photo polygon")).toHaveCount(100);
  await page.getByText("Analyze Video",{exact:true}).click();
  await expect(page.getByRole("progressbar")).toBeVisible({timeout:10000});
  await page.screenshot({path:path.join(dir!,"processing.png"),fullPage:true});
  const player=page.getByLabel("Annotated recording");
  await expect(player).toBeVisible({timeout:160000});
  await expect(page.locator(".va-current dd")).toHaveText(["100","91","9","0"]);
  await expect(page.locator(".va-plots .recharts-wrapper")).toHaveCount(2);
  await expect.poll(()=>player.evaluate(v=>(v as HTMLVideoElement).duration)).toBeCloseTo(3,1);
  await player.evaluate(v=>{(v as HTMLVideoElement).currentTime=1.5;});
  await expect.poll(() => player.evaluate(node => {
    const video = node as HTMLVideoElement;
    return !video.seeking && video.readyState >= 2;
  })).toBe(true);
  await expect(page.locator(".va-clock")).toContainText("1.000 s");
  for(const width of [1440,320]){
    await page.setViewportSize({width,height:920});
    await page.evaluate(()=>window.scrollTo({top:0,behavior:"instant"}));
    await expect.poll(()=>page.evaluate(()=>document.documentElement.scrollWidth)).toBe(width);
    await page.screenshot({path:path.join(dir!,"video-"+width+".png"),fullPage:true});
  }
  for(const [title,file] of [["Download Annotated Video","browser.mp4"],["Export Results JSON","browser.json"],["Export Results CSV","browser.csv"]]){
    const download=page.waitForEvent("download");
    await page.getByText(title,{exact:true}).click();
    await (await download).saveAs(path.join(dir!,file));
  }
  expect(JSON.parse(await readFile(path.join(dir!,"browser.json"),"utf8")).observations).toHaveLength(3);
  expect((await readFile(path.join(dir!,"browser.csv"),"utf8")).split("\n")).toHaveLength(4);
  await page.getByRole("button",{name:"Detection Debug Mode"}).click();
  await expect(page.locator(".debug tbody tr")).toHaveCount(100);
  await expect(page.locator(".debug rect")).toHaveCount(82);
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBe(320);
  for (const format of ["JSON","CSV"]) {
    const download=page.waitForEvent("download");
    await page.getByText("Export Diagnostics "+format,{exact:true}).click();
    await (await download).saveAs(path.join(dir!,"video-debug."+format.toLowerCase()));
  }
  await page.getByRole("button",{name:"Detection Debug Mode"}).click();
  await expect(page.locator(".debug tbody")).toHaveCount(0);
});
