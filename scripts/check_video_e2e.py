"""Sprint 7.9.3: bounded recorded-video check against an isolated HTTP API."""

import argparse
import json
import socket
import sys
from contextlib import contextmanager
from datetime import datetime
from itertools import islice
from multiprocessing import get_context
from pathlib import Path
from statistics import mean
from threading import Thread
from time import perf_counter, sleep

import httpx

CAM = "demo-camera"
BASE = "/api/v1/cameras/" + CAM
VIDEO = Path("data/demo/parking_demo.mp4")
STEP = 8
LIMIT = 54


def check(condition, detail):
    if not condition:
        raise RuntimeError(str(detail))


def serve(root, channel):
    import uvicorn

    from parkvision_api.config import Settings
    from parkvision_api.main import create_app

    app = create_app(
        Settings(
            _env_file=None,
            database_path=root / "run.db",
            frames_dir=root / "frames",
            worker_stale_after_seconds=30,
        )
    )
    check(
        not {
            "cv2",
            "torch",
            "ultralytics",
            "shapely",
            "parkvision.models",
        }.intersection(sys.modules),
        "API imported vision",
    )
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning", access_log=False))

    def shutdown():
        try:
            channel.recv()
        finally:
            server.should_exit = True

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen()
        channel.send(sock.getsockname()[1])
        Thread(target=shutdown, daemon=True).start()
        server.run(sockets=[sock])


@contextmanager
def api(root):
    ctx = get_context("spawn")
    parent, child = ctx.Pipe()
    process = ctx.Process(target=serve, args=(root, child))
    process.start()
    child.close()
    try:
        check(parent.poll(30), "API startup timeout")
        port = parent.recv()
        with httpx.Client(
            base_url=f"http://127.0.0.1:{port}", timeout=15, trust_env=False
        ) as client:
            for _ in range(100):
                try:
                    if client.get("/health").is_success:
                        break
                except httpx.TransportError:
                    pass
                sleep(0.05)
            else:
                raise RuntimeError("No HTTP server")
            print("HTTP", port, flush=True)
            yield client
    finally:
        if process.is_alive():
            parent.send("stop")
        process.join(20)
        parent.close()
        check(process.exitcode == 0, "HTTP server did not exit cleanly")


def save(path, data):
    with path.open("x", encoding="utf8") as stream:
        json.dump(data, stream, indent=2, allow_nan=False)


def run(root):
    import cv2
    import yaml
    from scripts.demo_api import migrate_new

    from parkvision.acquisition import VideoFileSource
    from parkvision.inference.worker import Worker
    from parkvision.inference.yolo import YOLOv8sProvider
    from parkvision.roi import RoiSet
    from parkvision.storage.database import create_sqlite_engine
    from parkvision.storage.repositories import ParkingRepository

    rois = RoiSet.load("configs/parking_demo.json")
    check(rois.camera_id == CAM, "camera")
    cap = cv2.VideoCapture(str(VIDEO))
    try:
        fps = cap.get(cv2.CAP_PROP_FPS)
        check(
            cap.isOpened() and fps > 0 and cap.get(cv2.CAP_PROP_FRAME_COUNT) == 432,
            "recording",
        )
        check(
            (cap.get(3), cap.get(4)) == (rois.resolution.width, rois.resolution.height),
            "resolution",
        )
    finally:
        cap.release()
    threshold = yaml.safe_load(Path("configs/models.yaml").read_text())["pipeline"][
        "occupation_threshold"
    ]
    root.mkdir(parents=True, exist_ok=False)
    db = root / "run.db"
    migrate_new(db)
    engine = create_sqlite_engine(db)
    records = []

    class Replay(VideoFileSource):
        def frames(self):
            iterator = super().frames()
            try:
                for _ in range(LIMIT):
                    self.begin = perf_counter()
                    frame = next(islice(iterator, STEP - 1, STEP), None)
                    if frame is None:
                        break
                    self.index = frame.index
                    yield frame
            finally:
                iterator.close()

    source = Replay(VIDEO, CAM)

    class Monitor(ParkingRepository):
        def heartbeat(self, *args):
            super().heartbeat(*args)
            if args[2] != "ONLINE" or (
                records and records[-1]["timestamp"] == args[3].isoformat()
            ):
                return
            response = client.get(BASE + "/frame")
            done = perf_counter()
            response.raise_for_status()
            data = client.get(BASE + "/occupancy").raise_for_status().json()
            status = client.get(BASE + "/status").raise_for_status().json()
            key = data["id"]
            record = self.latest(CAM)
            check(
                response.headers["x-frame-synthetic"] == "false"
                and int(response.headers["x-snapshot-id"]) == key == record.id,
                "frame identity",
            )
            check(
                response.headers["x-frame-timestamp"]
                == data["timestamp"]
                == status["last_frame_at"]
                and datetime.fromisoformat(data["timestamp"]) == args[3],
                "timestamp",
            )
            check(
                response.headers["x-pipeline-version"]
                == data["pipeline_version"]
                == record.pipeline_version,
                "pipeline",
            )
            check(
                not data["is_stale"]
                and not status["is_stale"]
                and not status["heartbeat_stale"]
                and status["camera_status"] == "ONLINE",
                "freshness",
            )
            check(record.snapshot.to_dict()["states"] == data["states"], "states")
            states = data["states"]
            occupied = sum(v["status"] == "OCCUPIED" for v in states.values())
            known = sum(v["status"] != "UNKNOWN" for v in states.values())
            check(
                len(states) == len(rois.rois)
                and data["known_count"] == known
                and data["unknown_count"] == len(states) - known
                and data["occupied_count"] == occupied
                and data["occupancy_ratio"] == (occupied / known if known else None),
                "counts",
            )
            with (root / f"{key:02}.jpg").open("xb") as out:
                out.write(response.content)
            item = dict(
                index=source.index,
                timestamp=args[3].isoformat(),
                latency_ms=(done - source.begin) * 1000,
                begin=source.begin,
                done=done,
                raw={
                    k: "OCCUPIED" if v["confidence"] >= threshold else "FREE"
                    for k, v in states.items()
                },
                snapshot=data,
                status=status,
            )
            records.append(item)
            save(root / f"{key:02}.json", item)
            print(key, source.index, occupied, round(item["latency_ms"], 1), flush=True)
            if key == 1:
                paths = client.get("/openapi.json").json()["paths"]
                codes = {
                    path: client.get(path.replace("{id}", CAM)).status_code
                    for path in paths
                }
                save(root / "routes.json", codes)
                check(len(codes) == 12 and set(codes.values()) == {200}, codes)

    try:
        repo = Monitor(engine)
        repo.create_camera(CAM, "Recorded parking demo")
        for roi in rois.to_dict()["rois"]:
            repo.save_space(CAM, roi["id"], roi["points"])
        with api(root) as client:
            check(client.get(BASE + "/frame").status_code == 204, "expected empty")
            provider = YOLOv8sProvider(source, rois)
            worker = Worker(
                repo, CAM, provider, frames_dir=root / "frames", interval=0.001
            )
            check(worker.run() == 0 and len(records) == LIMIT, "worker incomplete")
            stopped = client.get(BASE + "/status").json()
            check(
                stopped["worker_status"] == "STOPPED"
                and stopped["camera_status"] == "OFFLINE"
                and stopped["is_stale"],
                stopped,
            )
            check(
                client.get(BASE + "/frame").status_code == 409
                and client.get(BASE + "/occupancy").json()["is_stale"],
                "after stop",
            )
            history = client.get(BASE + "/history?limit=100").json()["items"]
            check(
                [s["id"] for s in history]
                == [r["snapshot"]["id"] for r in reversed(records)],
                "history",
            )
            aggregates = {}
            for unit in ("hour", "day"):
                result = (
                    client.get(BASE + "/analytics", params={"granularity": unit})
                    .raise_for_status()
                    .json()
                )
                summary = result["summary"]
                check(
                    summary["sample_count"] == LIMIT
                    and abs(
                        summary["average_occupancy"]
                        - mean(s["occupancy_ratio"] for s in history)
                    )
                    < 1e-10,
                    "aggregate",
                )
                aggregates[unit] = result
            save(root / "after.json", dict(stopped=stopped, aggregates=aggregates))
        summarize(root, records, fps)
    finally:
        engine.dispose()


def summarize(root, records, fps):
    import numpy as np

    times = [r["latency_ms"] for r in records]
    events = []
    for i, row in enumerate(records):
        for k, state in row["snapshot"]["states"].items():
            previous = records[i - 1]["snapshot"]["states"][k]["status"]
            raw = row["raw"][k]
            confirmed = i >= 2 and all(
                r["raw"][k] == raw for r in records[i - 2 : i + 1]
            )
            check(
                state["status"] == (raw if i == 0 or confirmed else previous),
                "temporal",
            )
            if i and state["status"] != previous:
                first = records[i - 2]
                events.append(
                    dict(
                        roi=k,
                        to=raw,
                        first=first["index"],
                        confirmed=row["index"],
                        video_s=(row["index"] - first["index"]) / fps,
                        elapsed_s=row["done"] - first["done"],
                    )
                )
    stats = dict(
        frames=len(times),
        mean_ms=mean(times),
        p50_ms=float(np.percentile(times, 50)),
        p95_ms=float(np.percentile(times, 95)),
        fps=len(times) / (records[-1]["done"] - records[0]["begin"]),
        events=events,
    )
    save(root / "summary.json", stats)
    print(stats)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    run(parser.parse_args().directory.resolve())
