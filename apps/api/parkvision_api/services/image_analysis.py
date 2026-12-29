"""Lazy image analysis service."""

import base64
import json
from pathlib import Path
from threading import Lock

from parkvision_api.schemas.image_analysis import ImageAnalysisResponse


class ImageAnalysisService:
    def __init__(self, config: Path) -> None:
        self._config = config
        self._analyzer = None
        self._lock = Lock()
        self.compute = Lock()

    def analyze(
        self,
        image_bytes: bytes,
        roi_json: str,
        mime: str | None = None,
    ) -> ImageAnalysisResponse:
        from parkvision.inference.image_analysis import validate_image

        rois = parse_regions(roi_json)
        validate_image(image_bytes, rois, mime)
        result = self.analyzer().analyze(image_bytes, rois, mime)

        encoded = base64.b64encode(result.annotated_image).decode("ascii")

        return ImageAnalysisResponse(
            **result.to_dict(),
            annotated_image=f"data:image/jpeg;base64,{encoded}",
        )

    def analyzer(self):
        from parkvision.inference.image_analysis import ImageAnalyzer

        with self._lock:
            if self._analyzer is None:
                try:
                    self._analyzer = ImageAnalyzer(self._config)
                except Exception as exc:
                    raise OSError("Cannot initialize image analysis") from exc
            return self._analyzer

    def close(self) -> None:
        with self._lock:
            if self._analyzer is not None:
                self._analyzer.close()
                self._analyzer = None


def parse_regions(roi_json: str):
    from parkvision.roi import RoiSet

    try:
        document = json.loads(roi_json)
        entries = document["rois"]
        if not isinstance(entries, list) or not 1 <= len(entries) <= 500:
            raise ValueError("Expected 1 to 500 parking ROIs")
        for entry in entries:
            if len(entry["points"]) > 128 or len(entry["id"]) > 128:
                raise ValueError("ROI exceeds 128 vertices or ID characters")
        rois = RoiSet.from_dict(document)
    except (ValueError, TypeError, KeyError, OverflowError, RecursionError) as exc:
        raise ValueError("Invalid ROI configuration (1-500 simple polygons)") from exc

    return rois
