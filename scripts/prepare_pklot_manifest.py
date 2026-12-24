import json
from collections import Counter
from datetime import datetime
from pathlib import Path
from xml.etree import ElementTree as ET

from parkvision.evaluation.manifest import (
    DatasetRecord,
    split_records,
    validate_split_groups,
)

ROOT = Path("data/raw/PKLot/PKLot")
OUTPUT = Path("data/processed/pklot-frames.jsonl")


def read_frame(xml_path):
    camera, weather, day, _ = xml_path.relative_to(ROOT).parts

    image_path = xml_path.with_suffix(".jpg")

    if not image_path.is_file():
        raise FileNotFoundError(image_path)

    timestamp = datetime.strptime(
        xml_path.stem, "%Y-%m-%d_%H_%M_%S"
    ).isoformat()

    tree = ET.parse(xml_path)
    rois = []
    skipped = Counter()

    for space in tree.getroot().findall("space"):
        occupied = space.get("occupied")

        # Ne pas inventer de label pour une annotation absente
        if occupied not in ("0", "1"):
            skipped["unlabeled"] += 1
            continue

        points = [
            [int(point.attrib["x"]), int(point.attrib["y"])]
            for point in space.findall("contour/point")
        ]

        if len(points) < 3:
            skipped["invalid_contours"] += 1
            continue

        rois.append({
            "id": space.attrib["id"],
            "points": points,
            "label": "OCCUPIED" if occupied == "1" else "FREE",
        })

    frame = {
        "path": image_path.as_posix(),
        "camera_id": camera,
        "session_id": f"{camera}:{day}",
        "group": f"pklot:{day}",
        "weather": weather,
        "timestamp": timestamp,
        "resolution": {"width": 1280, "height": 720},
        "rois": rois,
    }

    return frame, skipped


def main():
    if OUTPUT.exists():
        raise FileExistsError(
            "Manifest already exists. Preserve the existing split."
        )

    xml_files = sorted(ROOT.rglob("*.xml"))

    if not xml_files:
        raise RuntimeError("No PKLot annotations found")

    records = []
    skipped_annotations = Counter()

    print(f"XML files found: {len(xml_files)}")

    # 1. Extraire les vérités terrain
    for xml_path in xml_files:
        frame, skipped = read_frame(xml_path)
        skipped_annotations.update(skipped)

        for roi in frame["rois"]:
            records.append(
                DatasetRecord(
                    path=frame["path"],
                    camera_id=frame["camera_id"],
                    session_id=frame["session_id"],
                    roi_id=roi["id"],
                    label=roi["label"],
                    timestamp=frame["timestamp"],
                    group=frame["group"],
                )
            )

    # 2. Réutiliser le partitionnement existant
    split = split_records(
        records,
        ratios=(0.70, 0.15, 0.15),
        seed=42,
    )

    validate_split_groups(split)

    split_by_group = {
        record.group_key: record.split
        for record in split
    }

    sample_counts = Counter(
        record.split for record in split
    )

    total = len(split)
    del records, split

    # 3. Générer le manifeste des images complètes
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    temporary = OUTPUT.with_suffix(".tmp")
    frame_counts = Counter()

    with temporary.open("w", encoding="utf-8") as f:
        for xml_path in xml_files:
            frame, _ = read_frame(xml_path)

            if not frame["rois"]:
                continue

            frame["split"] = split_by_group[frame["group"]]

            f.write(
                json.dumps(frame, ensure_ascii=False) + "\n"
            )

            frame_counts[frame["split"]] += 1

    temporary.replace(OUTPUT)

    print(f"Total labeled spaces: {total}")
    print(f"Skipped annotations: {dict(skipped_annotations)}")
    print(f"Frames per split: {dict(frame_counts)}")
    print(f"Spaces per split: {dict(sample_counts)}")
    print("Group leakage check: PASSED")
    print(f"Manifest saved: {OUTPUT}")


if __name__ == "__main__":
    main()