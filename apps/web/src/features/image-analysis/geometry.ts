export type Size = { width: number; height: number };
export type Region = { id: string; points: number[][] };
export type Parking = { camera_id: string; resolution: Size; rois: Region[] };

export function fileError(file: File) {
  if (!/\.(jpe?g|png)$/i.test(file.name) || !["image/jpeg", "image/png"].includes(file.type))
    return "Choose a JPEG or PNG image.";
  if (!file.size || file.size > 10 * 1024 * 1024) return "Choose a non-empty image up to 10 MiB.";
}

export function pixel(x: number, y: number, rect: Size & { left: number; top: number }, image: Size) {
  const map = (ratio: number, size: number) => Math.max(0, Math.min(size - 1, Math.floor(ratio * size)));
  return [map((x - rect.left) / rect.width, image.width), map((y - rect.top) / rect.height, image.height)];
}

function turn([x,y]: number[], a: number[], b: number[]) {
  return (a[0]-x)*(b[1]-y) - (b[0]-x)*(a[1]-y);
}

function intersects(a: number[], b: number[], c: number[], d: number[]) {
  return [0,1].every(i => Math.max(Math.min(a[i],b[i]), Math.min(c[i],d[i])) <=
    Math.min(Math.max(a[i],b[i]), Math.max(c[i],d[i]))) &&
    turn(a,b,c)*turn(a,b,d) <= 0 && turn(c,d,a)*turn(c,d,b) <= 0;
}

export function validPolygon(points: number[][], size: Size) {
  if (!Array.isArray(points) || points.length < 3 || points.length > 128 ||
    !points.every(p => Array.isArray(p) && p.length === 2 && p.every(Number.isFinite) &&
      p[0] >= 0 && p[1] >= 0 && p[0] < size.width && p[1] < size.height)) return false;
  const n = points.length;
  if (new Set(points.map(p => p.join(","))).size !== n) return false;
  let area = 0;
  for (let i = 0; i < n; i++) {
    const a = points[i], b = points[(i+1)%n];
    area += a[0]*b[1] - a[1]*b[0];
    for (let j = i+2; j < n; j++) {
      if ((j+1)%n !== i && intersects(a,b,points[j],points[(j+1)%n])) return false;
    }
  }
  return area !== 0;
}

export function compatible(doc: Parking, size: Size) {
  return typeof doc?.camera_id === "string" && !!doc.camera_id.trim() &&
    doc.resolution?.width === size.width && doc.resolution.height === size.height &&
    Array.isArray(doc.rois) && doc.rois.length > 0 && doc.rois.length <= 500 &&
    doc.rois.every(r => typeof r?.id === "string" && r.id.trim() && r.id.length <= 128 &&
      validPolygon(r.points, size)) && new Set(doc.rois.map(r => r.id)).size === doc.rois.length;
}

export function nextId(regions: Region[]) {
  let i = 1;
  while (regions.some(r => r.id === "A"+String(i).padStart(2,"0"))) i++;
  return "A"+String(i).padStart(2,"0");
}

export function download(name: string, object: unknown) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([JSON.stringify(object, null, 2)], { type: "application/json" }));
  link.download = name + ".json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}
