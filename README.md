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
| In Progress | Sprint 6 benchmark protocol; real PKLot data and final model selection remain |
| Implemented | Sprint 5 occupancy association and temporal validation |
| Planned | Occupancy history and statistics, backend storage and dashboard |

## Technical Architecture

In Sprint 0, Next.js checks FastAPI over HTTP on each homepage request.

```mermaid
flowchart LR
    B[Browser] --> WEB[Next.js]
    WEB -->|GET /health| API[FastAPI]
```

The target architecture adds an inference worker that runs independently of browser requests and writes occupancy results to embedded SQLite.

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

Evaluate YOLO and Faster R-CNN vehicle boxes and Mask R-CNN instance masks with pretrained COCO weights. For ResNet18, initialize from ImageNet and train the binary classification head with the backbone frozen. Consider partial fine-tuning if validation warrants it. Select and configure a single default model after benchmarking.

```mermaid
flowchart TD
    C[COCO weights] --> D["YOLO / Faster R-CNN / Mask R-CNN"]
    I[ImageNet weights] --> R[ResNet18 transfer learning]
    T["CNRPark+EXT training split"] --> R
    D --> B[Common PKLot validation benchmark]
    R --> B
    B --> G{Meets agreed criteria?}
    G -->|Yes| F[Lock candidate and thresholds]
    G -->|No| A[Targeted adaptation and revalidation]
    A --> B
    F --> E[Independent final evaluation]
    E --> S[Document and configure the default model]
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

Python 3.11, uv, FastAPI, Uvicorn, Pydantic Settings, SQLAlchemy, SQLite and Alembic. Next.js App Router, React, TypeScript, Tailwind CSS, ESLint and npm. Pytest, HTTPX, Ruff, Docker Compose and GitHub Actions. OpenCV, NumPy, Shapely, PyTorch, Torchvision, Ultralytics, scikit-learn, pandas, Matplotlib and MLflow are optional Python profiles. Recharts and Lucide React are planned for the dashboard sprint.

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

Start one process per terminal.

```sh
uv run --locked uvicorn parkvision_api.main:app --reload
npm --prefix apps/web run dev
```

Open [ParkVision](http://localhost:3000) and [Swagger UI](http://127.0.0.1:8000/docs). The API serves its health response at [GET /health](http://127.0.0.1:8000/health). See [development](docs/development.md) for PowerShell, Linux, environment overrides, and optional GPU setup.

## Docker Deployment

```sh
docker compose up --build --wait
uv run --locked python scripts/smoke_test.py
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

`parkvision.evaluation` provides group-safe benchmark metrics, threshold selection on validation data and a single isolated test evaluation. The benchmark runner accepts four probability columns in one JSON document:

```text
yolo_probability
faster_rcnn_probability
mask_rcnn_probability
resnet18_probability
```

Run a benchmark with:

```powershell
uv run --locked --extra vision --extra cpu --extra training python scripts/benchmark_models.py `
  data/processed/model-benchmark.json `
  --output experiments/model-benchmark.json
```

The test partition must not be used until thresholds and candidate selection are fixed. No default model is selected until real comparative data is available.

## Testing and Code Quality

Run `make check` or the commands in [testing](docs/testing.md). Sprint 1 through Sprint 4 unit tests use synthetic images, an MP4, fake captures, synthetic polygons, fake model outputs and manifest fixtures; they need no camera, GPU, model weights or large dataset. Run the HTTP smoke test after starting both services. CI checks Python with the `vision` extra and the frontend in separate jobs on pushes to `main` and manual runs.

## Development Roadmap

Infrastructure → Acquisition → ROI Manager → Pretrained detectors → ResNet18 and datasets → Occupancy Engine → Benchmark → API and storage → Web integration and release. See [Plan.md](Plan.md).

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

The Sprint 0 homepage reports API availability. Live monitoring, persistence, the benchmark, and parking settings are scheduled for later sprints. See the [Sprint 0 report](docs/sprint-reports/sprint-00.md) for executed checks.

## Official References

- AI and vision. [Ultralytics](https://docs.ultralytics.com/), [Torchvision models](https://docs.pytorch.org/vision/stable/models.html), [PyTorch transfer learning](https://docs.pytorch.org/tutorials/beginner/transfer_learning_tutorial.html), [OpenCV](https://docs.opencv.org/), [MLflow](https://mlflow.org/docs/latest/).
- Data. [COCO](https://cocodataset.org/), [ImageNet](https://image-net.org/), [CNRPark+EXT](https://cnrpark.it/), [PKLot](https://web.inf.ufpr.br/vri/databases/parking-lot-database/).
- Application and infrastructure. [FastAPI](https://fastapi.tiangolo.com/), [Next.js](https://nextjs.org/docs), [uv](https://docs.astral.sh/uv/), [GitHub Actions](https://docs.github.com/en/actions).
