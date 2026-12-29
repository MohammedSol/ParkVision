"use client";

import { ParkingEditor } from "./parking-editor";
import { useEffect, useRef, useState } from "react";
import { ImagePlus, ScanSearch, Upload, Pentagon } from "lucide-react";
import { Button, Card, PageHeader } from "@/components/ui/primitives";
import { fileError, type Size } from "./geometry";
import { RunAnalysis } from "./results";
import "./analysis.css";

type Photo = Size & { file: File; src: string };

export function ImageAnalysis() {
  const [photo, setPhoto] = useState<Photo>();
  const [error, setError] = useState("");
  const [dragging, setDragging] = useState(false);
  const [busy, setBusy] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const serial = useRef(0);

  useEffect(() => () => { if (photo) URL.revokeObjectURL(photo.src); }, [photo]);

  async function choose(file?: File) {
    if (!file || busy) return;
    const id = ++serial.current;
    const invalid = fileError(file);
    if (invalid) return setError(invalid);
    const src = URL.createObjectURL(file);
    const preview = new window.Image();
    preview.src = src;
    try {
      await preview.decode();
      if (id !== serial.current) return URL.revokeObjectURL(src);
      const { naturalWidth: width, naturalHeight: height } = preview;
      if (!width || !height || width*height > 16000000 || Math.max(width,height) > 8192) {
        URL.revokeObjectURL(src);
        return setError("Use at most 16 megapixels and 8192 pixels per side.");
      }
      setError("");
      setPhoto({ file, src, width, height });
    } catch {
      URL.revokeObjectURL(src);
      if (id === serial.current) setError("This image could not be decoded.");
    }
  }

  return <div className="ia">
    <PageHeader title="Image Analysis"><p>Inspect a single parking image without changing live history.</p></PageHeader>
    <input hidden ref={input} aria-label="Parking image" type="file" accept=".jpg,.jpeg,.png" disabled={busy}
      onChange={e => { void choose(e.target.files?.[0]); e.target.value = ""; }} />
    <Card className="ia-upload" data-drag={dragging}
      onDragOver={e => { e.preventDefault(); setDragging(true); }}
      onDragLeave={() => setDragging(false)}
      onDrop={e => { e.preventDefault(); setDragging(false); void choose(e.dataTransfer.files[0]); }}>
      <div className="ia-row">
        <span className="tile-icon"><ImagePlus /></span>
        <div className="ia-grow"><h2>{photo?.file.name ?? "Drop a parking image here"}</h2>
          <p>{photo ? `${photo.width} × ${photo.height} px · ${(photo.file.size/1024).toFixed(1)} KiB · ${photo.file.type}` : "JPEG or PNG · Up to 10 MiB and 16 MP"}</p></div>
        <Button disabled={busy} onClick={() => input.current?.click()}><Upload size={17}/>{photo ? "Replace image" : "Choose image"}</Button>
        {photo && <button disabled={busy} onClick={() => { serial.current++; setPhoto(undefined); setError(""); }}>Remove</button>}
      </div>
      {error && <p role="alert">{error}</p>}
    </Card>
    {photo ? <ParkingEditor key={photo.src} photo={photo} busy={busy}>
      {(payload, ready) => <RunAnalysis key={payload+ready} photo={photo} payload={payload} ready={ready} setBusy={setBusy}/>}
    </ParkingEditor> :
      <div className="ia-intro">{([
        [ImagePlus, "Choose a view", "Use a clear, still photo with the entire parking area in frame."],
        [Pentagon, "Define parking spaces", "Use active camera regions, import a JSON file or draw each space."],
        [ScanSearch, "Review occupancy", "YOLOv8s detects vehicles. Parking boundaries must be supplied separately."],
      ] as const).map(([Icon, title, text]) => <Card key={String(title)}><Icon aria-hidden="true"/><h3>{String(title)}</h3><p>{String(text)}</p></Card>)}</div>}
  </div>;
}
