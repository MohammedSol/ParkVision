"""Test static parking image analysis using the PUCPR recording."""

import json
from pathlib import Path

import cv2

from parkvision.inference.image_analysis import ImageAnalyzer
from parkvision.roi import RoiSet

BASE = Path(".local/phase92-final")
OUTPUT = Path(".local/image-analysis")

OUTPUT.mkdir(parents=True, exist_ok=True)

# 1. Load parking ROIs
rois = RoiSet.load(BASE / "rois.json")

print(f"Camera: {rois.camera_id}")
print(f"Parking spaces: {len(rois.rois)}")

# 2. Extract one image from the video
capture = cv2.VideoCapture(str(BASE / "pklot.avi"))

try:
    success, image = capture.read()
finally:
    capture.release()

if not success or image is None:
    raise RuntimeError("Unable to extract image from recording")

success, encoded = cv2.imencode(".png", image)

if not success:
    raise RuntimeError("Unable to encode image")

image_bytes = encoded.tobytes()

(OUTPUT / "original.png").write_bytes(image_bytes)

# 3. Load YOLOv8s
print("\nLoading YOLOv8s...")
analyzer = ImageAnalyzer()

# 4. Analyze the image
try:
    print("Analyzing parking image...")
    result = analyzer.analyze(image_bytes, rois)
finally:
    analyzer.close()

# 5. Save results
(OUTPUT / "annotated.jpg").write_bytes(result.annotated_image)

(OUTPUT / "results.json").write_text(
    json.dumps(result.to_dict(), indent=2),
    encoding="utf-8",
)

# 6. Display statistics
print("\n=== IMAGE ANALYSIS RESULTS ===")
print(f"Total spaces:    {result.total_count}")
print(f"Free spaces:     {result.free_count}")
print(f"Occupied spaces: {result.snapshot.occupied_count}")
print(f"Unknown spaces:  {result.snapshot.unknown_count}")
print(f"Vehicles:        {result.vehicle_count}")

ratio = result.snapshot.occupancy_ratio

if ratio is not None:
    print(f"Occupancy rate:  {ratio:.2%}")

print(f"Inference time:  {result.inference_ms:.2f} ms")
print(f"Processing time: {result.processing_ms:.2f} ms")

print("\nResults saved to:", OUTPUT.resolve())
