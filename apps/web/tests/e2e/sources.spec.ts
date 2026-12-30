import {test,expect} from "@playwright/test";

test("managed PKLot replay with real inference and restart",async ({page,request})=>{
  test.skip(!process.env.PARKVISION_SOURCE_TEST,"Requires isolated writable vision API and PKLot");
  test.setTimeout(150000);
  const root="/api/parkvision/api/v1/sources";
  const id="Replay-"+Date.now();
  const button=(name:string)=>page.getByRole("button",{name,exact:true});
  page.on("dialog",d=>d.accept());
  await page.goto("/settings");
  await page.getByLabel("Managed source").selectOption("");
  await page.getByLabel("Camera ID",{exact:true}).fill(id);
  await page.getByLabel("Camera Name",{exact:true}).fill("PKLot");
  await page.getByLabel(/Analysis Interval/).fill("2");
  await page.getByLabel("Video Upload").setInputFiles("../../.local/phase92-final/pklot.avi");
  await button("Test Connection & Preview").click();
  await expect(page.getByAltText("Original parking view")).toBeVisible({timeout:15000});
  await page.getByLabel("ROI document").setInputFiles("../../.local/phase92-final/rois.json");
  await button("Save Source").click();
  await expect(page.getByLabel("Managed source")).toHaveValue(id);
  await button("Test Connection & Preview").click();
  await expect(page.locator(".ia-photo polygon")).toHaveCount(100);
  await button("Save Source").click();
  const image=page.getByAltText(/Annotated parking snapshot/);
  try {
    await button("Start Monitoring").click();
    await expect(page).toHaveURL(new RegExp("camera="+id+"$"));
    await expect(image).toBeVisible({timeout:60000});
    const first=await image.getAttribute("alt");
    await expect(image).not.toHaveAttribute("alt",first!,{timeout:20000});
    await expect(image).toBeVisible();
    await page.goto("/settings");
    await button("Restart Monitoring").click();
    await expect(image).toBeVisible({timeout:25000});
    await page.goto("/settings");
    await button("Stop Monitoring").click();
    await expect(page.getByText(/Worker Status .*idle/)).toBeVisible({timeout:15000});
  } finally {
    const state=await (await request.get(root)).json();
    if(state.active===id) await request.post(root+"/"+id+"/stop",{headers:{Origin:new URL(page.url()).origin},data:{}});
  }
});

test("network configuration hides playback controls and blocks inline credentials", async ({page})=>{
  await page.route("**/api/v1/sources",route=>route.fulfill({json:{
    active:null,busy:false,phase:"idle",sources:[],network_enabled:true,
  }}));
  await page.goto("/settings");
  const preview=page.getByRole("button",{name:"Test Connection & Preview"});
  for(const kind of ["phone","ip"]){
    await page.getByLabel("Source Type").selectOption(kind);
    await expect(page.getByLabel("Loop Playback")).toHaveCount(0);
    const url=page.getByLabel("Camera Stream URL");
    await url.fill("http://user:example@192.168.1.10/video");
    await expect(preview).toBeDisabled();
    await url.fill("http://192.168.1.10/video");
    await expect(preview).toBeEnabled();
  }
});
