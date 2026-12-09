"""Run one pretrained detector on a local video."""

import argparse

import cv2

from parkvision.acquisition import AcquisitionError, VideoFileSource
from parkvision.common import draw_detections
from parkvision.models import create_detector


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", help="local video path")
    parser.add_argument(
        "--model", choices=("yolo", "faster-rcnn", "mask-rcnn"), required=True
    )
    parser.add_argument("--weights", required=True, help="local weights or model name")
    parser.add_argument("--device", default="cpu", help="cpu or cuda")
    parser.add_argument("--threshold", type=float, default=0.25)
    parser.add_argument("--max-frames", type=int)
    parser.add_argument("--headless", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        with (
            create_detector(
                args.model,
                args.weights,
                threshold=args.threshold,
                device=args.device,
            ) as detector,
            VideoFileSource(args.video) as source,
        ):
            for frame in source:
                detections = detector.detect(frame)
                print(f"frame={frame.index} detections={len(detections)}")
                if not args.headless:
                    rendered = draw_detections(frame.image, detections)
                    cv2.imshow("ParkVision detections", rendered)
                    if cv2.waitKey(1) & 0xFF == ord("q"):
                        break
                if args.max_frames is not None and frame.index + 1 >= args.max_frames:
                    break
    except (AcquisitionError, ImportError, ValueError) as exc:
        print(f"Inference error: {exc}")
        return 1
    finally:
        if not args.headless:
            cv2.destroyAllWindows()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
