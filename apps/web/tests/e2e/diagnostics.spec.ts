import { test, expect } from "@playwright/test";
import path from "node:path";
import type { components } from '../../src/generated/openapi';
import { readFile, writeFile } from "node:fs/promises";

for (const [frames,mode,finalCount] of [[3,"Stable",0],[2,"Balanced",2],[1,"Instant detection",9]] as const) {
  test("parking1 at 1 FPS during held frames with "+mode, async ({page}, info) => {
    const source = process.env.PARKVISION_PARKING1_DIR;
    test.skip(!source, "Requires parking1.mp4, parking1_rois.json and the vision API");
    test.setTimeout(240000);
    const output = process.env.PARKVISION_VIDEO_TEST ?? info.outputDir;
    const prefix = path.join(output,"parking1-"+frames+"-");
    await page.setViewportSize({width:1440,height:980});
    await page.goto("/video-analysis");
    const picker=page.waitForEvent("filechooser");
    await page.getByRole("button",{name:"Choose video"}).click();
    const preview=page.waitForResponse(r=>r.url().endsWith("/video/preview"),{timeout:60000});
    await (await picker).setFiles(path.join(source!, "parking1.mp4"));
    expect((await preview).status()).toBe(200);
    await expect(page.getByLabel("Analysis frequency")).toHaveValue("1");
    const selector=page.getByLabel("Temporal stabilization");
    await expect(selector).toHaveValue("3");
    await expect(page.getByText(/for time-lapse videos/)).toBeVisible();
    if(frames!==3) await selector.selectOption(String(frames));
    await page.getByLabel("ROI document").setInputFiles(path.join(source!, "parking1_rois.json"));
    await expect(page.locator(".ia-photo polygon")).toHaveCount(11);
    if(process.env.PARKVISION_VIDEO_TEST)
      await page.locator(".ia-row").filter({has:selector}).last().screenshot({path:prefix+"selector.png"});
    const started=page.waitForResponse(r=>r.request().method()==="POST" && r.url().endsWith("/analyze/video"));
    await page.getByText("Analyze Video",{exact:true}).click();
    const response=await started;
    expect(response.status()).toBe(202);
    expect(response.request().postDataJSON().confirmation_frames).toBe(frames);
    const jobUrl=response.url()+"/"+(await response.json()).job_id;
    await expect(selector).toBeDisabled();
    const player = page.getByLabel("Annotated recording");
    await expect(player).toBeVisible({timeout:195000});
    await expect(page.getByRole("region",{name:"Video results"})).toContainText(mode+" ("+frames);
    for (const format of ["JSON","CSV"]) {
      const file=page.waitForEvent("download");
      await page.getByText("Export Results "+format,{exact:true}).click();
      const target=prefix+"results."+format.toLowerCase();
      await (await file).saveAs(target);
      const contents=await readFile(target,"utf8");
      if(format==="JSON") {
        const result:components["schemas"]["VideoResults"]=JSON.parse(contents);
        expect(result.stabilization_mode).toBe(mode);
        expect(result.confirmation_frames).toBe(frames);
        expect(result.observations.map(o=>o.frame)).toEqual([0,30,60,90,120,150,180]);
        const observations=[];
        for(const row of result.observations) {
          const reply=await page.request.get(jobUrl+"/diagnostics/"+row.frame);
          expect(reply.ok()).toBe(true);
          const details:components["schemas"]["VideoDiagnostics"]=await reply.json();
          delete details.preview;
          expect(details.stabilization_mode).toBe(mode);
          expect(details.confirmation_frames).toBe(frames);
          expect(details.regions.filter(r=>r.final==="OCCUPIED")).toHaveLength(row.occupied);
          if(frames===1) expect(details.regions.every(r=>r.raw===r.final)).toBe(true);
          observations.push(details);
        }
        await writeFile(prefix+"observations.json",JSON.stringify(observations,null,2));
      } else expect(contents).toContain(","+mode+","+frames);
    }
    const posts:string[] = [];
    page.on("request", req => { if(req.method()==="POST") posts.push(req.url()); });
    const debug = page.locator(".debug");
    await debug.getByText("Detection Debug Mode").click();
    await expect(debug.locator(".eyebrow")).toContainText("OBSERVED");
    await expect(debug.locator("tbody tr")).toHaveCount(11);
    await player.evaluate(node=>{(node as HTMLVideoElement).currentTime=6.2;});
    await expect(debug.locator(".eyebrow")).toContainText(/HELD.*Frame 180$/);
    // A004 is empty and its spurious detection is very close to the confidence cutoff.
    await expect(debug.locator("dd").nth(3)).toHaveText("9");
    await expect(debug.locator("dd").nth(4)).toHaveText(String(finalCount));
    await expect(debug).toContainText(mode);
    await debug.getByLabel("Show Raw Occupancy").check();
    await expect(debug.locator("polygon")).toHaveCount(22);
    for (const format of ["JSON","CSV"]) {
      const file=page.waitForEvent("download");
      await debug.getByText("Export Diagnostics "+format).click();
      const target=prefix+"debug."+format.toLowerCase();
      await (await file).saveAs(target);
      const contents=await readFile(target,"utf8");
      if(format==="JSON") {
        const details=JSON.parse(contents);
        expect(details.frame).toBe(180);
        expect(details.stabilization_mode).toBe(mode);
        expect(details.confirmation_frames).toBe(frames);
        const occupied=details.regions.filter((r:{raw:string})=>r.raw==="OCCUPIED");
        await expect(debug.locator("dd").nth(3)).toHaveText(String(occupied.length));
        expect(occupied.map((r:{roi_id:string})=>r.roi_id)).toEqual(expect.arrayContaining(
          ["A002","A003","A004","A005","A007","A008","A009","A010","A011"]));
      } else {
        expect(contents).toContain('"'+mode+'"');
        if(frames===3) expect(contents).toContain('"OCCUPIED","FREE",3');
      }
    }
    for (const width of [1440,320]) {
      await page.setViewportSize({width,height:950});
      await expect.poll(()=>page.evaluate(()=>document.documentElement.scrollWidth)).toBe(width);
      await debug.screenshot({path:prefix+"debug-"+width+".png"});
    }
    await player.evaluate(node=>{(node as HTMLVideoElement).currentTime=0;});
    await expect(debug.locator(".eyebrow")).toContainText(/OBSERVED.*Frame 0$/);
    await expect(debug.locator("dd").nth(3)).toHaveText("0");
    await debug.getByText("Detection Debug Mode").click();
    await selector.selectOption(frames===1 ? "3" : "1");
    await expect(player).toHaveCount(0);
    expect(posts).toEqual([]);
  });
}
