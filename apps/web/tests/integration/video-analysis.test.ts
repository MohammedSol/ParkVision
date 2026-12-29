import { afterEach, expect, it, vi } from "vitest";
import { GET, POST, DELETE } from "@/app/api/parkvision/[[...path]]/route";
import { videoPath, prefix } from "@/lib/api/endpoints";
import { observationAt, csv } from "@/features/video-analysis/model";

const base = "http://localhost"+prefix+videoPath;
const path = base + "/" + "a".repeat(32);
afterEach(() => vi.unstubAllGlobals());

it("streams multipart without rebuilding the boundary",async () => {
  const type = "multipart/form-data; boundary=foo";
  const req = new Request(base+"/preview",{method:"POST",body:"abc",
    headers:{"Content-Type":type,"Content-Length":"3",cookie:"private"}});
  const fetcher = vi.fn(async (_url:URL, init: RequestInit) => {
    expect(init.redirect).toBe("error");
    expect(init.body).toBe(req.body);
    const headers = new Headers(init.headers);
    expect(headers.get("content-type")).toBe(type);
    expect(headers.has("cookie")).toBe(false);
    return Response.json({detail:"corrupt"},{status:422});
  });
  vi.stubGlobal("fetch",fetcher);
  expect((await POST(req)).status).toBe(422);
  expect(fetcher).toHaveBeenCalledOnce();
});

it("streams MP4 ranges and allows cancellation only for a job ID",async () => {
  const body = new Response("abc",{status:206,headers:{"content-type":"video/mp4","content-range":"bytes 0-2/8"}});
  const fetcher = vi.fn(async (_url:URL,init: RequestInit) => {
    if (init.method === "DELETE") return Response.json({},{status:202});
    expect(new Headers(init.headers).get("range")).toBe("bytes=0-2");
    return body;
  });
  vi.stubGlobal("fetch",fetcher);
  const res = await GET(new Request(path+"/download",{headers:{Range:"bytes=0-2"}}));
  expect(res.body).toBe(body.body);
  expect(res.headers.get("content-range")).toBe("bytes 0-2/8");
  expect(res.status).toBe(206);
  expect((await DELETE(new Request(path,{method:"DELETE"}))).status).toBe(202);
});

it("rejects invalid paths, ranges and oversized uploads locally", async () => {
  const mock=vi.fn();
  vi.stubGlobal("fetch",mock);
  for(const url of [path+"/status?job=x",base+"/a%2fb/status",base+"/preview",path+"/secret"])
    expect((await GET(new Request(url))).status).toBe(404);
  expect((await GET(new Request(path+"/download",{headers:{Range:"bytes=0-1,3-4"}}))).status).toBe(416);
  expect((await DELETE(new Request(path+"/results",{method:"DELETE"}))).status).toBe(404);
  const large = new Request(base+"/preview",{method:"POST",body:"x",headers:{"Content-Length":"210000000"}});
  expect((await POST(large)).status).toBe(413);
  expect(mock).not.toHaveBeenCalled();
});

it("relays only integer observation IDs for diagnostics and preserves a missing frame", async () => {
  const url=path+"/diagnostics/";
  const fetcher=vi.fn(async ()=>Response.json({detail:"No observation for this frame"},{status:404}));
  vi.stubGlobal("fetch",fetcher);
  for(const invalid of ["-1","0.5","12/extra","0000000","1?frame=0"])
    expect((await GET(new Request(url+invalid))).status).toBe(404);
  expect((await DELETE(new Request(url+"1",{method:"DELETE"}))).status).toBe(404);
  expect(fetcher).not.toHaveBeenCalled();
  const response=await GET(new Request(url+"179"));
  expect(response.status).toBe(404);
  expect(await response.json()).toEqual({detail:"No observation for this frame"});
  expect(fetcher).toHaveBeenCalledOnce();
});

it("holds the latest actual observation and exports only measured rows", () => {
  const first={frame:0,time:0,free:1,occupied:0,unknown:0,ratio:0,inference_ms:42,vehicles:0};
  const rows=[first,{...first,time:2,frame:4,ratio:1,free:0,occupied:1}];
  expect(observationAt(rows,1.999)).toBe(first);
  expect(observationAt(rows,2)).toBe(rows[1]);
  const exported = csv({observations:rows,stabilization_mode:"Balanced",confirmation_frames:2});
  expect(exported.split("\r\n")).toHaveLength(3);
  expect(exported).toContain("4,2,0,1,0,1,0,42,Balanced,2");
});
