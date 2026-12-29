"""Read-only loopback acceptance probe for a running ParkVision Compose demo."""

import argparse
import json
from io import BytesIO
from pathlib import Path
from time import monotonic, sleep

import httpx
from PIL import Image


def inspect(client, camera):
    base = "/api/v1/cameras/" + camera
    schema = client.get("/openapi.json").raise_for_status().json()
    if schema != json.loads(
        Path("docs/openapi-v1.json").read_text(encoding="utf-8-sig")
    ):
        raise ValueError("Unexpected OpenAPI schema")
    results = {}
    for route, methods in schema["paths"].items():
        if "get" not in methods or "{job_id}" in route:
            continue
        response = client.get(route.replace("{id}", camera))
        results[route] = response.status_code
    if len(results) != 12 or set(results.values()) != {200}:
        raise ValueError(results)
    for _ in range(5):
        snapshot = client.get(base + "/occupancy").raise_for_status().json()
        jpeg = client.get(base + "/frame").raise_for_status()
        if str(snapshot["id"]) == jpeg.headers["x-snapshot-id"]:
            break
    else:
        raise ValueError("Snapshot changed repeatedly")
    synthetic = snapshot["pipeline_version"] == "mock-v1"
    if (
        snapshot["is_stale"] is not False
        or jpeg.headers["x-frame-synthetic"] != str(synthetic).lower()
        or jpeg.headers["x-frame-timestamp"] != snapshot["timestamp"]
        or jpeg.headers["x-pipeline-version"] != snapshot["pipeline_version"]
    ):
        raise ValueError("Freshness or provenance mismatch")
    with Image.open(BytesIO(jpeg.content)) as image:
        image.load()
        if image.format != "JPEG":
            raise ValueError("Invalid encoding")
    states = snapshot["states"].values()
    n = sum(s["status"] == "OCCUPIED" for s in states)
    known = sum(s["status"] != "UNKNOWN" for s in states)
    if (n, known, len(states) - known, n / known if known else None) != (
        snapshot["occupied_count"],
        snapshot["known_count"],
        snapshot["unknown_count"],
        snapshot["occupancy_ratio"],
    ):
        raise ValueError("Incorrect counts")
    analytics = client.get(base + "/analytics").raise_for_status().json()["summary"]
    print(
        "12 GET 200, OpenAPI identical",
        camera,
        snapshot["id"],
        snapshot["timestamp"],
        n,
        known,
        synthetic,
        image.size,
        analytics,
        flush=True,
    )
    return snapshot, jpeg.content


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("port", type=int)
    parser.add_argument("camera", choices=["CAM-01", "PUCPR"])
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--captures", type=int, default=1)
    args = parser.parse_args()
    if args.archive:
        args.archive.mkdir(parents=True, exist_ok=False)
    with httpx.Client(
        base_url=f"http://127.0.0.1:{args.port}", trust_env=False, timeout=20
    ) as client:
        base = "/api/v1/cameras/" + args.camera
        end = monotonic() + 170
        seen = set()
        while len(seen) < args.captures:
            if monotonic() > end:
                raise TimeoutError(seen)
            try:
                r = client.get(base + "/occupancy")
            except httpx.ConnectError:
                sleep(0.5)
                continue
            if (
                r.status_code == 200
                and r.json()["is_stale"] is False
                and r.json()["id"] not in seen
            ):
                snapshot, jpeg = inspect(client, args.camera)
                key = snapshot["id"]
                seen.add(key)
                if args.archive:
                    (args.archive / f"{key}.jpg").write_bytes(jpeg)
                    (args.archive / f"{key}.json").write_text(
                        json.dumps(snapshot, indent=2)
                    )
            else:
                sleep(0.5)


if __name__ == "__main__":
    main()
