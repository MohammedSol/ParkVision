import argparse
import json

import cv2
import numpy as np

from parkvision.acquisition import VideoFileSource
from parkvision.common import draw_detections
from parkvision.models import create_detector
from parkvision.occupancy import (
    OccupancyEngine,
    OccupancyPolicy,
    OccupancyStatus,
)
from parkvision.roi import Resolution, Roi, RoiSet


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-frames", type=int, default=10)
    parser.add_argument("--headless", action="store_true")
    args = parser.parse_args()

    # 1. Charger les ROI
    with open("configs/parking_demo.json", encoding="utf-8") as f:
        config = json.load(f)

    resolution = config["resolution"]

    roi_set = RoiSet(
        config["camera_id"],
        Resolution(
            resolution["width"],
            resolution["height"],
        ),
        tuple(
            Roi(
                roi["id"],
                tuple(tuple(p) for p in roi["points"]),
            )
            for roi in config["rois"]
        ),
    )

    # 2. Initialiser le moteur d'occupation
    engine = OccupancyEngine(
        roi_set,
        OccupancyPolicy(confirmation_frames=3),
    )

    colors = {
        OccupancyStatus.FREE: (0, 255, 0),
        OccupancyStatus.OCCUPIED: (0, 0, 255),
        OccupancyStatus.UNKNOWN: (128, 128, 128),
    }

    rendered = None

    # 3. Charger YOLO et la vidéo
    with (
        create_detector(
            "yolo",
            "yolov8s.pt",
            threshold=0.25,
            device="cpu",
        ) as detector,
        VideoFileSource(
            "data/demo/parking_demo.mp4"
        ) as source,
    ):
        for frame in source:

            if frame.image.shape[:2] != (
                resolution["height"],
                resolution["width"],
            ):
                raise ValueError("Resolution incompatible avec les ROI")

            # 4. Détecter les véhicules
            detections = detector.detect(frame)

            # 5. Calculer l'occupation
            snapshot = engine.evaluate(detections)

            rendered = draw_detections(
                frame.image.copy(), detections
            )

            # 6. Dessiner les ROI
            for roi in config["rois"]:
                roi_id = roi["id"]
                status = snapshot.states[roi_id].status
                color = colors[status]

                points = np.array(
                    roi["points"],
                    dtype=np.int32,
                )

                cv2.polylines(
                    rendered, [points], True, color, 4
                )

                x, y = points[0]

                cv2.putText(
                    rendered,
                    f"{roi_id}: {status.name}",
                    (x, y - 10),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.7,
                    color,
                    2,
                )

            # 7. Afficher les indicateurs
            occupied = snapshot.occupied_count
            free = snapshot.known_count - occupied
            unknown = snapshot.unknown_count

            ratio = snapshot.occupancy_ratio
            rate = f"{ratio:.2%}" if ratio is not None else "N/A"

            summary = (
                f"frame={frame.index} | FREE={free} | "
                f"OCCUPIED={occupied} | UNKNOWN={unknown} | "
                f"Occupancy={rate}"
            )

            print(summary)

            cv2.putText(
                rendered,
                summary,
                (30, 40),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.9,
                (255, 255, 255),
                2,
            )

            if not args.headless:
                preview = cv2.resize(rendered, (1280, 720))
                cv2.imshow("ParkVision Occupancy", preview)

                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break

            if frame.index + 1 >= args.max_frames:
                break

    # 8. Sauvegarder la dernière frame annotée
    if rendered is not None:
        cv2.imwrite(
            "data/demo/occupancy_preview.jpg",
            rendered,
        )

    if not args.headless:
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()