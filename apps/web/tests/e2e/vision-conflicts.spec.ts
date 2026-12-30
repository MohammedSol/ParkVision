import { test, expect, type Page } from "@playwright/test";
import path from "node:path";

const root = "/api/parkvision/api/v1/sources";
test.use({actionTimeout: 15000});

async function choose(page: Page, name: string, file: string) {
  const picker = page.waitForEvent("filechooser", {timeout: 15000});
  await page.getByRole("button", {name}).click();
  await (await picker).setFiles(file);
}

async function prepareImage(page: Page) {
  await page.goto("/image-analysis");
  await choose(page, "Choose image", "../../.local/image-analysis/original.png");
  await page.getByLabel("ROI document").setInputFiles("../../.local/phase92-final/rois.json");
  await expect(page.locator(".ia-photo polygon")).toHaveCount(100);
}

async function analyze(page: Page, expected: number) {
  const response = page.waitForResponse(r => r.url().endsWith("/analyze/image"), {timeout: 125000});
  await page.getByRole("button", {name: "Analyze Image"}).click();
  expect((await response).status()).toBe(expected);
  if (expected === 200) {
    await expect(page.locator(".ia-metrics dd").first()).toHaveText("100");
    await expect(page.getByRole("main").getByRole("alert")).toHaveCount(0);
  }
}

test("Live Monitoring conflict opens Stop Monitoring and preserves the image for retry", async ({page, request}) => {
  const id = process.env.PARKVISION_CONFLICT_SOURCE;
  test.skip(!id, "Requires an idle managed replay and PUCPR image");
  test.setTimeout(180000);
  expect((await (await request.get(root)).json()).busy).toBe(false);
  await page.goto("/settings");
  await page.getByLabel("Managed source").selectOption(id!);
  try {
    await page.getByRole("button", {name:"Start Monitoring", exact:true}).click();
    await page.getByAltText(/Annotated parking snapshot/).waitFor({timeout:60000});
    await prepareImage(page);
    await analyze(page, 409);
    await expect(page.getByRole("main").getByRole("alert")).toContainText("Live Monitoring");
    const popup = page.waitForEvent("popup", {timeout: 15000});
    await page.getByRole("link", {name:/Open Parking Settings/}).click();
    const settings = await popup;
    settings.on("dialog", d => d.accept());
    await expect(settings.getByLabel("Managed source")).toHaveValue(id!);
    await settings.getByRole("button", {name:"Stop Monitoring"}).click();
    await expect(settings.getByText(/Worker Status .*idle/)).toBeVisible({timeout:30000});
    await settings.close();
    await analyze(page, 200);
  } finally {
    if ((await (await request.get(root)).json()).active === id)
      await request.post(root+"/"+id+"/stop", {headers:{Origin:new URL(page.url()).origin},data:{}});
  }
});

test("Video Analysis conflict opens the current job and allows cancellation before retry", async ({page, request}) => {
  const dir = process.env.PARKVISION_PARKING1_DIR;
  test.skip(!dir || !process.env.PARKVISION_CONFLICT_SOURCE, "Requires managed vision, parking1 and PUCPR");
  test.setTimeout(180000);
  await prepareImage(page);
  const video = await page.context().newPage();
  await video.goto("/video-analysis");
  await choose(video, "Choose video", path.join(dir!, "parking1.mp4"));
  await video.getByLabel("Analysis frequency").selectOption("all");
  await video.getByLabel("ROI document").setInputFiles(path.join(dir!, "parking1_rois.json"));
  const start = video.waitForResponse(r => r.url().endsWith("/analyze/video"));
  await video.getByRole("button", {name:"Analyze Video"}).click();
  const response = await start;
  expect(response.status()).toBe(202);
  const {job_id} = await response.json();
  try {
    await video.close();
    await analyze(page, 409);
    await expect(page.getByRole("main").getByRole("alert")).toContainText("Video Analysis");
    const popup = page.waitForEvent("popup", {timeout: 15000});
    await page.getByRole("link", {name:/Open Video Analysis/}).click();
    const controls = await popup;
    await controls.getByRole("button", {name:"Cancel video analysis"}).click();
    await expect(controls.getByText(/CANCELLED/)).toBeVisible({timeout:45000});
    await controls.close();
    await analyze(page, 200);
  } finally {
    if ((await (await request.get(root)).json()).active_video_job === job_id)
      await request.delete(response.url()+"/"+job_id);
  }
});
