"""Display frames from a local image, MP4 file or IP Webcam URL."""

import argparse

import cv2

from parkvision.acquisition import AcquisitionError, create_source


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", help="image path, MP4 path or IP Webcam URL")
    parser.add_argument(
        "--kind",
        choices=("auto", "image", "video", "ip"),
        default="auto",
        help="source type; auto detects local images and network URLs",
    )
    parser.add_argument("--max-frames", type=int, help="stop after this many frames")
    parser.add_argument(
        "--headless",
        action="store_true",
        help="print frame metadata without opening a GUI window",
    )
    parser.add_argument("--reconnect-attempts", type=int, default=3)
    parser.add_argument("--reconnect-delay", type=float, default=1.0)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        with create_source(
            args.source,
            kind=args.kind,
            max_reconnect_attempts=args.reconnect_attempts,
            reconnect_delay=args.reconnect_delay,
        ) as source:
            for frame in source:
                print(
                    f"frame={frame.index} source={frame.source_id} "
                    f"resolution={frame.width}x{frame.height} "
                    f"timestamp={frame.timestamp.isoformat()}"
                )
                if not args.headless:
                    cv2.imshow("ParkVision acquisition", frame.image)
                    if cv2.waitKey(1) & 0xFF == ord("q"):
                        break
                if args.max_frames is not None and frame.index + 1 >= args.max_frames:
                    break
    except AcquisitionError as exc:
        print(f"Acquisition error: {exc}")
        return 1
    finally:
        if not args.headless:
            cv2.destroyAllWindows()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
