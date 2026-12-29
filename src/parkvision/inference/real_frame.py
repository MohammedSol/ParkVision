"""Annotate a decoded frame with confirmed states and a provenance footer."""

import cv2

from parkvision.acquisition import Frame
from parkvision.contracts.occupancy import OccupancySnapshot, OccupancyStatus
from parkvision.roi import RoiSet, draw_rois

COLORS = {
    OccupancyStatus.FREE: (40, 220, 40),
    OccupancyStatus.OCCUPIED: (0, 130, 255),
    OccupancyStatus.UNKNOWN: (0, 255, 255),
}


def render_real(
    frame: Frame, rois: RoiSet, snapshot: OccupancySnapshot, key: int
) -> bytes:
    if (
        frame.timestamp != snapshot.timestamp
        or frame.source_id != snapshot.camera_id
        or rois.camera_id != snapshot.camera_id
        or snapshot.states.keys() != {r.id for r in rois.rois}
    ):
        raise ValueError("Image and observation disagree")
    kind = {"video": "RECORDING", "image": "IMAGE", "ip_webcam": "IP SOURCE"}.get(
        frame.metadata.get("source_type"), "CAPTURE"
    )
    title = (
        f"ParkVision  /  {kind}  /  {snapshot.camera_id[:24]}  /  #{key}  /  "
        f"{snapshot.timestamp:%Y-%m-%d %H:%M:%S} UTC"
    )
    image = annotate(frame, rois, snapshot, title)
    ok, encoded = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 94])
    if not ok:
        raise ValueError("JPEG encoding failed")
    return encoded.tobytes()


def annotate(frame: Frame, rois: RoiSet, snapshot: OccupancySnapshot, title: str):
    """Render a BGR frame with a caller-supplied provenance label."""
    image = frame.image
    groups = {}
    for status, color in COLORS.items():
        group = tuple(r for r in rois.rois if snapshot.states[r.id].status == status)
        groups[status] = len(group)
        if group:
            image = draw_rois(
                image, RoiSet(rois.camera_id, rois.resolution, group), color=color
            )
    width = max(800, frame.width)
    image = cv2.copyMakeBorder(
        image, 0, 76, 0, width - frame.width, cv2.BORDER_CONSTANT, value=(29, 23, 14)
    )
    cv2.putText(
        image,
        title,
        (16, frame.height + 25),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.52,
        (245, 245, 245),
        1,
        cv2.LINE_AA,
    )
    for i, (status, color) in enumerate(COLORS.items()):
        cv2.putText(
            image,
            f"{status.value}  {groups[status]}",
            (16 + i * 220, frame.height + 58),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.64,
            color,
            2,
            cv2.LINE_AA,
        )
    return image
