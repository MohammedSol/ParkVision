"""Image-coordinate vehicle to parking space scores."""

import numpy as np
import shapely as sh

METHODS = ("box", "roi", "iou", "bottom", "weighted")


def scores(rois, detections, method, *, matches=None):
    """Maximum score per ROI. Weighted means ROI coverage times confidence."""
    if method not in METHODS:
        raise ValueError(method)
    result = np.zeros(len(rois))
    if matches is not None:
        matches.clear()
        matches.extend([None] * len(rois))
    if not detections:
        return result
    polygons = np.array([sh.Polygon(r["points"]) for r in rois])
    x, y, right, bottom = np.array([d.box for d in detections]).T
    boxes = sh.box(x, y, right, bottom)
    i, j = sh.STRtree(boxes).query(polygons)
    a, b = polygons[i], boxes[j]
    intersection = sh.area(sh.intersection(a, b))
    if method == "bottom":
        values = sh.covers(a, sh.points((x[j] + right[j]) / 2, bottom[j])) & (
            intersection > 0
        )
    elif method == "box":
        values = intersection / sh.area(b)
    elif method == "iou":
        values = intersection / (sh.area(a) + sh.area(b) - intersection)
    else:
        values = intersection / sh.area(a)
        if method == "weighted":
            values *= np.array([d.score for d in detections])[j]
    np.maximum.at(result, i, values)
    if matches is not None:
        # Stable tie-break by detector order. Touching alone is not an association.
        for region, vehicle in zip(
            i[(values == result[i]) & (values > 0)],
            j[(values == result[i]) & (values > 0)],
            strict=True,
        ):
            if matches[region] is None or vehicle < matches[region]:
                matches[region] = int(vehicle)
    return result.clip(0, 1)
