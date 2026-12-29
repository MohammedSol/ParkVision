import { afterEach, expect, it, vi } from "vitest";
import { GET, POST } from "@/app/api/parkvision/[[...path]]/route";
import { analysisPath, prefix } from "@/lib/api/endpoints";
import { analyzeImage } from "@/lib/api/client";

const url = "http://localhost" + prefix + analysisPath;
afterEach(() => vi.unstubAllGlobals());
it("forwards multipart bytes and boundary only to analysis with redirects disabled", async () => {
  const data = new FormData();
  data.set("image",new File(["hello"],"photo.png"));
  data.set("rois","{}");
  const req = new Request(url,{method:"POST",body:data,headers:{Cookie:"private"}});
  const bytes = await req.clone().arrayBuffer();
  vi.stubGlobal("fetch",async (target: URL, options: RequestInit) => {
    expect(target.pathname).toBe(analysisPath);
    expect(options.method).toBe("POST");
    expect(options.redirect).toBe("error");
    expect(options.headers).toEqual({"Content-Type":req.headers.get("content-type")});
    expect(await (options.body as Blob).arrayBuffer()).toEqual(bytes);
    return Response.json({detail:"Invalid ROI"},{status:422});
  });
  expect((await POST(req)).status).toBe(422);
});
it("blocks other routes, large envelopes, cross-site posts and missing boundaries", async () => {
  const fetcher = vi.fn();
  vi.stubGlobal("fetch",fetcher);
  const send = (path: string, headers: HeadersInit = {}) => POST(new Request(path,{method:"POST",body:"x",headers}));
  expect((await GET(new Request(url))).status).toBe(404);
  expect((await send(url+"?x=1")).status).toBe(404);
  expect((await send("http://localhost"+prefix+"/api/v1/cameras")).status).toBe(404);
  expect((await send(url)).status).toBe(415);
  expect((await send(url,{"sec-fetch-site":"cross-site"})).status).toBe(403);
  const type={"Content-Type":"multipart/form-data; boundary=X"};
  expect((await send(url,{...type,"Content-Length":"12000000"})).status).toBe(413);
  expect((await POST(new Request(url,{method:"POST",headers:type,body:new Uint8Array(11534337)}))).status).toBe(413);
  expect(fetcher).not.toHaveBeenCalled();
});
it("exposes disabled service errors through the typed client",async () => {
  vi.stubGlobal("fetch",async () => Response.json({detail:"disabled"},{status:503}));
  await expect(analyzeImage(new File(["x"],"test.png"),"{}",new AbortController().signal)).rejects.toMatchObject({status:503});
});
