# ParkVision — Real-Time Parking Occupancy Detection & Analytics

ParkVision is a computer vision project for measuring parking occupancy from images, recordings, and live camera feeds.

## Problem Statement

Drivers and facility operators need timely occupancy information. Manual counts are hard to maintain across cameras, lighting conditions, and busy periods.

## Project Objectives

Estimate occupancy per parking space, measure model accuracy and runtime on common data, and serve current and historical occupancy through a web interface.

## Proposed Solution

Use polygonal regions of interest (ROIs) with either vehicle detection, instance segmentation, or per-space classification. Convert model outputs into FREE, OCCUPIED, or UNKNOWN and use temporal validation before publishing occupancy.

## Key Features and Current Project Status

| Status | Scope |
| --- | --- |
| Implemented | FastAPI health endpoint and OpenAPI, Next.js homepage with live backend status, dependency locks, local checks and CI/Docker configuration, Sprint 1 OpenCV acquisition, Sprint 2 ROI validation, Sprint 3 detector contracts, and Sprint 4 dataset/ResNet18 scaffolding |
| Sprint 6 | YOLOv8s selected. Functional acceptance approved with documented scientific limitations. |
| Implemented | Sprint 5 occupancy association and temporal validation |
| Validated locally | Sprint 7 mock and CPU YOLOv8s workers, SQLite history, hourly and daily analytics, 12 GET routes, supervision and verified JPEG delivery on recordings. |
| Implemented | Dashboard and [Image Analysis](docs/image-analysis.md). Upload a still photo, draw spaces or load regions, then review and export YOLOv8s occupancy independently of live history. |
| Still open | Physical camera trials and final sign-off. |

### Backend handoff

Start with the [Windows and Docker guide](docs/backend.md). See the [architecture](docs/architecture.md), [schema](docs/storage.md), [REST examples](docs/api.md), [OpenAPI export](docs/openapi-v1.json), [analytics](docs/analytics.md), [Next.js handoff](docs/sprint-08-contracts.md) and [Sprint 7 report](docs/sprint-reports/sprint-07.md). The demo uses synthetic observations. Keep it separate from the scientific benchmark.

## Technical Architecture

In Sprint 0, Next.js checks FastAPI over HTTP on each homepage request.

```mermaid
flowchart LR
    B[Browser] --> WEB[Next.js]
    WEB -->|GET /health| API[FastAPI]
```

The worker defaults to mock observations. See the [YOLOv8s recording demo](docs/sprint-reports/sprint-07.md#phase-92) for an isolated SQLite database and real annotated JPEGs.

```mermaid
flowchart LR
    V["Images / MP4 / IP Webcam"] --> CV[OpenCV]
    subgraph Worker[Inference worker]
        CV --> ROI[ROI Manager]
        ROI --> AI[AI Engine]
        AI --> OCC[Occupancy Engine]
    end
    OCC -->|Writes occupancy| DB[(SQLite)]
    API[FastAPI] -->|Reads occupancy| DB
    WEB[Next.js] -->|HTTP| API
```

## AI Model Strategy

YOLOv8s is the selected detector. The benchmark compares three pipelines. Mask R-CNN was excluded after the CPU pilot.

```mermaid
flowchart TD
    C[COCO weights] --> D["YOLOv8s / Faster R-CNN"]
    R[ResNet18 occupancy checkpoint] --> B[PKLot validation]
    D --> B
    B --> F[Freeze Macro-F1 thresholds]
    F --> E[Compare three models on PKLot test]
    E --> S[Select YOLOv8s for Phase 9]
```

Report accuracy, precision, recall, F1, confusion matrix, UNKNOWN rate, FPS, latency, and peak GPU memory where measurable. Detection mAP requires box annotations and mask mAP requires segmentation annotations.

## Data Flow

```mermaid
flowchart LR
    A[Capture] --> P[Preprocess]
    P --> M[Selected model]
    M --> O[Occupancy calculation]
    O --> T[Temporal validation]
    T --> S[Storage]
    S --> H[HTTP API]
    H --> W[Dashboard]
```

## Datasets

COCO and ImageNet provide pretrained weights. CNRPark+EXT supports ResNet18 training and validation. PKLot supports common occupancy benchmarking. Custom data supports field tests and optional adaptation. Group splits by camera, session, or sequence and hold out the final test partition. See [dataset protocol](docs/datasets.md).

## Technology Stack

Python 3.11, uv, FastAPI, Uvicorn, Pydantic Settings, SQLAlchemy, SQLite and Alembic. Next.js App Router, React, TypeScript, Tailwind CSS, Recharts, Lucide React, ESLint and npm. Pytest, HTTPX, Ruff, Docker Compose and GitHub Actions. OpenCV, NumPy, Shapely, PyTorch, Torchvision, Ultralytics, scikit-learn, pandas, Matplotlib and MLflow are optional Python profiles.

## Repository Structure

```text
apps/api/      FastAPI application
apps/web/      Next.js homepage and server-side health check
src/parkvision/ Python computer vision package (including OpenCV acquisition)
configs/       Example configuration contracts, including camera URLs
data/          Dataset layout
models/        Local model artifact policy
experiments/   Experiment tracking policy
notebooks/     Exploration directory
scripts/       Environment diagnostics and HTTP smoke test
tests/         Unit, integration and import checks
infra/docker/  Service images
.github/       CI workflow
docs/          Architecture, development, testing and sprint reports
```

## Getting Started

Install Python 3.11, uv and Node.js 24 LTS. Run from the repository root.

```sh
uv sync --locked
npm --prefix apps/web ci
```

## Local Development

For the original health page, start one process per terminal. For business routes, first initialize an isolated database as described in the [backend guide](docs/backend.md).

```sh
uv run --locked uvicorn parkvision_api.main:app --reload
npm --prefix apps/web run dev
```

Open [ParkVision](http://localhost:3000) and [Swagger UI](http://127.0.0.1:8000/docs). The API serves its health response at [GET /health](http://127.0.0.1:8000/health). See [development](docs/development.md) for PowerShell, Linux, environment overrides, and optional GPU setup.

## Docker Deployment

For the local YOLOv8s demonstration, follow the [offline Compose procedure](docs/camera-sources.md#soutenance-docker-hors-ligne) and open [Parking Settings](http://127.0.0.1:3000/settings). The pvdefense project keeps recorded sources and history across stops. See [validation results and limitations](docs/sprint-reports/live-monitoring.md).

[Video Analysis](docs/video-analysis.md) accepts a fixed-view MP4 or AVI, reuses the parking region editor and tracks occupancy across sampled frames. Review the synchronized H.264 recording, charts and JSON/CSV exports. The optional vision API runs one video job at a time, separately from live history.

[Detection Debug Mode](docs/detection-diagnostics.md) shows vehicle boxes, per-space overlap and raw versus confirmed occupancy in both analysis tools. Export the selected observation as JSON or CSV without running inference again.

The default API runs without YOLO. For the CPU upload demo use [the vision override and PUCPR walkthrough](docs/image-analysis.md). It mounts an existing checkpoint read-only and requires no continuous worker.

Use [the backend demonstration guide](docs/backend.md#soutenance-du-backend) for the isolated Compose project, read-only checkpoint and ROI mounts, readiness probes and shutdown. See [Phase 9.4 evidence](docs/sprint-reports/sprint-07.md#phase-94). Explicitly select backend services to leave the web service out.

```sh
docker compose config --quiet
docker compose --profile mock config --quiet
docker compose --profile yolo config --quiet
```

## Sprint 1 acquisition

The acquisition layer exposes `FrameSource`, `ImageSource`, `VideoFileSource` and `IpWebcamSource` from `parkvision.acquisition`. Every frame is an 8-bit NumPy array in BGR order with a UTC timestamp, source ID, zero-based index, resolution and source metadata. Image sources yield one frame; video files stop cleanly at end-of-file; IP Webcam streams retry a bounded number of times after an unavailable connection or interrupted read.

Set the IP Webcam URL outside Git, for example in PowerShell:

```powershell
$env:PARKVISION_CAMERA_URL = "http://<phone-ip>:8080/video"
```

The example camera contract is in `configs/cameras.example.yaml`. To display an image, MP4 or configured stream:

```powershell
uv run --locked --extra vision python scripts/demo_acquisition.py data/samples/reference.png --kind image
uv run --locked --extra vision python scripts/demo_acquisition.py path/to/video.mp4 --kind video
uv run --locked --extra vision python scripts/demo_acquisition.py $env:PARKVISION_CAMERA_URL --kind ip
```

Press `q` to stop the window. Add `--headless` to inspect frame metadata without a GUI and `--max-frames N` to limit playback.

## Sprint 2 ROI Manager

The ROI manager in `parkvision.roi` validates named parking-space polygons against a camera resolution. It rejects empty or duplicate IDs, repeated points, collinear polygons, self-intersections and out-of-bounds coordinates. Validated ROI sets can be saved to and loaded from JSON, then rendered as labeled BGR contours without modifying the input frame. The contract example is [configs/parking_spaces.example.json](configs/parking_spaces.example.json).

```powershell
uv run --locked --extra vision pytest tests/unit/test_roi.py -q
```

The JSON contract uses `camera_id`, `resolution.width`, `resolution.height`, and `rois[].points`. Keep the ROI resolution equal to the source frame resolution; rescaling belongs to a later calibration step.

## Sprint 3 detectors

`parkvision.common` exposes a shared `Detection` contract with an `xyxy` box, COCO class, confidence score and optional boolean mask. `parkvision.models` adapts YOLO, Faster R-CNN and Mask R-CNN outputs, filters COCO vehicle classes and releases models explicitly before the next one is loaded. Heavy dependencies and weights are loaded only when a detector is constructed.

Normalization tests run without Torch, Ultralytics or downloaded weights. Real CPU inference uses the optional CPU profile and the [detect_video.py](scripts/detect_video.py) script:

```powershell
uv sync --locked --extra vision --extra cpu
uv run --locked --extra vision --extra cpu python scripts/detect_video.py data/raw/parking_test.mp4 --model yolo --weights path/to/yolo.pt --max-frames 100
```

Use `--model faster-rcnn` or `--model mask-rcnn` with the corresponding local COCO weights. Add `--headless` to print counts without opening a window. Do not put model weights in Git.

## Sprint 4 datasets and ResNet18

`parkvision.evaluation` stores crop manifests with camera, session, ROI, timestamp and `FREE`/`OCCUPIED` labels. `split_records()` assigns complete camera/session groups to train, validation and test without crossing partitions. `parkvision.models.ResNet18Classifier` provides ImageNet-compatible ResNet18 inference, while `train_resnet18()` freezes the backbone and trains the binary head. Checkpoints can be reloaded with `ResNet18Classifier.from_checkpoint()`.

Prepare a CNRPark+EXT split manifest from its CSV and the two extracted patch archives, then train with the CPU and training profiles:

```powershell
uv run --locked --extra vision python scripts/prepare_cnrpark_manifest.py `
  C:\Users\HP\Downloads\CNRPark+EXT.csv `
  C:\Users\HP\Desktop\ParkVision\.local\datasets\cnrpark-patches `
  data/processed/cnrpark-ext-split.json `
  --cnr-ext-root C:\Users\HP\Desktop\ParkVision\.local\datasets\cnr-ext-patches

uv run --locked --extra vision --extra cpu --extra training python scripts/train_resnet18.py `
  data/processed/cnrpark-ext-split.json `
  --output models/resnet18-occupancy.ckpt
```

Datasets remain outside Git. Record their source version, usage conditions and group definition before training.

## Sprint 5 Occupancy Engine

`parkvision.occupancy` associates vehicle detections and optional ResNet18 predictions with a validated ROI set. Detection boxes and instance-segmentation masks contribute overlap evidence. For each parking space, the engine produces `FREE`, `OCCUPIED` or `UNKNOWN`, validates transitions across consecutive frames and calculates the known-space occupancy ratio.

```python
from parkvision.occupancy import OccupancyEngine, OccupancyPolicy

engine = OccupancyEngine(roi_set, OccupancyPolicy(confirmation_frames=3))
snapshot = engine.evaluate(detections, predictions=predictions)
```

## Sprint 6 benchmark

On 110,440 test spaces YOLOv8s reached 89.69% Macro-F1, 89.80% accuracy and 831.17 ms/frame on CPU. It missed 16.91% of occupied spaces. ResNet18 had the highest recall (91.63%). Selection followed review of test results.

See the [scientific report and acceptance review](docs/sprint-reports/sprint-06-benchmark.md), [Phase 9 configuration](configs/models.yaml) and [Sprint 8 benchmark data](docs/sprint-reports/sprint-06/benchmark.json). The synthetic backend remains separate.

With local manifests, prediction files, reports, checkpoint, the project environment, PyYAML and Matplotlib available, run `python scripts/audit_sprint06.py` from the repository root to verify the archived scores and regenerate the documentation exports. This runs no models.

## Testing and Code Quality

Run `make check` or the commands in [testing](docs/testing.md). Sprint 1 through Sprint 4 unit tests use synthetic images, an MP4, fake captures, synthetic polygons, fake model outputs and manifest fixtures; they need no camera, GPU, model weights or large dataset. Run the HTTP smoke test after starting both services. CI checks Python with the `vision` extra and the frontend in separate jobs on pushes to `main` and manual runs.

## Development Roadmap

Sprint 7 is under final review. The [Sprint 8 handoff](docs/sprint-08-contracts.md) documents read-only connections and the scientific JSON export. Physical network camera trials remain outstanding. See [Plan.md](Plan.md).

## Team and Collaboration

Mohammed Solimani, Ahmed, and Farah work sequentially on `main`. The owner reviews local checks and hands over only after the CI run for the published commit succeeds.

```mermaid
flowchart LR
    L[Update main] --> I[Local sprint]
    I --> T[Local and manual tests]
    T --> R[Peer review]
    R --> C[Commit and push]
    C --> G{GitHub Actions green?}
    G -->|No| I
    G -->|Yes| V[Publish sprint tag]
    V --> H[Handoff]
```

## Limitations and Future Work

The Sprint 0 homepage reports API availability. The backend now serves recorded occupancy and annotated or synthetic images. Dashboard integration remains pending. See the [Sprint 0 report](docs/sprint-reports/sprint-00.md) for executed checks.

## Official References

- AI and vision. [Ultralytics](https://docs.ultralytics.com/), [Torchvision models](https://docs.pytorch.org/vision/stable/models.html), [PyTorch transfer learning](https://docs.pytorch.org/tutorials/beginner/transfer_learning_tutorial.html), [OpenCV](https://docs.opencv.org/), [MLflow](https://mlflow.org/docs/latest/).
- Data. [COCO](https://cocodataset.org/), [ImageNet](https://image-net.org/), [CNRPark+EXT](https://cnrpark.it/), [PKLot](https://web.inf.ufpr.br/vri/databases/parking-lot-database/).
- Application and infrastructure. [FastAPI](https://fastapi.tiangolo.com/), [Next.js](https://nextjs.org/docs), [uv](https://docs.astral.sh/uv/), [GitHub Actions](https://docs.github.com/en/actions).

## Camera Source Configuration

Use [the offline demo and operator guide](docs/camera-sources.md) to start the local vision API and web app once. In Parking Settings, preview a recording or approved LAN camera, verify manual regions and save. Start, stop or restart monitoring in the browser. Replay contributes to history on every pass. Use a dedicated camera ID and database for demonstrations.

The default lightweight API does not manage sources. The optional vision deployment requires a shared server-only management key and a single API process. See the [validation report](docs/sprint-reports/live-monitoring.md).
