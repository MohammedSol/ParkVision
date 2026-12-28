"""Render a clearly marked parking schematic using the configured ROI vertices."""

from io import BytesIO

from PIL import Image, ImageDraw, ImageFont

from parkvision.storage.repositories import StoredSnapshot

COLORS = {"FREE": "#55e1b4", "OCCUPIED": "#ff946f", "UNKNOWN": "#f8d276"}


def render_synthetic(
    record: StoredSnapshot, polygons: dict[str, list[list[int]]]
) -> bytes:
    snap = record.snapshot
    canvas = Image.new("RGB", (960, 540), "#101d2c")
    draw = ImageDraw.Draw(canvas)
    title = ImageFont.load_default(size=26)
    label = ImageFont.load_default(size=18)
    small = ImageFont.load_default(size=15)
    draw.text(
        (32, 23), "ParkVision   /   " + snap.camera_id[:28], font=title, fill="white"
    )
    draw.rounded_rectangle((700, 18, 928, 58), radius=8, fill="#f8d276")
    draw.text((814, 38), "SYNTHETIC  /  MOCK", font=label, anchor="mm", fill="#101d2c")
    draw.text(
        (33, 64),
        f"Snapshot #{record.id}     {snap.timestamp.isoformat()}     "
        f"{record.pipeline_version}",
        fill="#abbed1",
        font=small,
    )
    draw.rounded_rectangle((28, 103, 932, 464), radius=16, fill="#1d3044")
    points = [p for key in snap.states for p in polygons[key]]
    xs, ys = zip(*points, strict=True)
    w, h = max(xs) - min(xs), max(ys) - min(ys)
    scale = min(830 / max(1, w), 300 / max(1, h))
    x0 = 480 - scale * (min(xs) + w / 2)
    y0 = 283 - scale * (min(ys) + h / 2)
    for key, state in snap.states.items():
        color = COLORS[state.status.value]
        poly = [(x0 + x * scale, y0 + y * scale) for x, y in polygons[key]]
        draw.polygon(poly, outline=color, width=3, fill="#132438")
        cx = sum(x for x, y in poly) / len(poly)
        cy = sum(y for x, y in poly) / len(poly)
        draw.text((cx, cy - 14), key[:18], fill="white", font=title, anchor="mm")
        draw.text(
            (cx, cy + 17), state.status.value, font=label, fill=color, anchor="mm"
        )
    for i, (status, color) in enumerate(COLORS.items()):
        x = 40 + 175 * i
        draw.ellipse((x, 496, x + 12, 508), fill=color)
        count = sum(s.status == status for s in snap.states.values())
        draw.text(
            (x + 23, 502), f"{status}  {count}", fill=color, font=small, anchor="lm"
        )
    ratio = "N/A" if snap.occupancy_ratio is None else f"{snap.occupancy_ratio:.1%}"
    draw.text((920, 501), f"Occupancy   {ratio}", font=label, fill="white", anchor="rm")
    output = BytesIO()
    canvas.save(output, format="JPEG", quality=90)
    return output.getvalue()
