"""Convert the official CNRPark+EXT CSV and patch archive into a split manifest."""

import argparse
import csv
from pathlib import Path, PurePosixPath

from parkvision.evaluation import DatasetRecord, save_manifest, split_records


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", help="downloaded CNRPark+EXT.csv")
    parser.add_argument("patch_root", help="extracted CNRPark patches directory")
    parser.add_argument("output", help="output split JSON manifest")
    parser.add_argument("--cnr-ext-root", help="extracted CNR-EXT patches directory")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--allow-missing", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    records, missing = read_records(
        Path(args.csv),
        Path(args.patch_root),
        Path(args.cnr_ext_root) if args.cnr_ext_root else None,
    )
    if missing and not args.allow_missing:
        examples = ", ".join(str(path) for path in missing[:3])
        raise FileNotFoundError(
            f"{len(missing)} patch files are missing; examples: {examples}"
        )
    split = split_records(records, seed=args.seed)
    save_manifest(args.output, split)
    counts = {
        name: sum(record.split == name for record in split)
        for name in ("train", "validation", "test")
    }
    print(
        f"records={len(split)} missing={len(missing)} splits={counts} "
        f"output={args.output}"
    )
    return 0


def read_records(
    csv_path: Path, patch_root: Path, cnr_ext_root: Path | None
) -> tuple[list[DatasetRecord], list[Path]]:
    records: list[DatasetRecord] = []
    missing: list[Path] = []
    with csv_path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        required = {
            "camera",
            "datetime",
            "image_url",
            "occupancy",
            "slot_id",
        }
        if not required.issubset(reader.fieldnames or set()):
            raise ValueError(f"CSV must contain columns: {sorted(required)}")
        for row in reader:
            prefix, relative = _patch_relative_path(row["image_url"])
            root = cnr_ext_root if prefix == "CNR-EXT" else patch_root
            if root is None:
                missing.append(Path(row["image_url"]))
                continue
            path = root / relative
            if not path.is_file():
                missing.append(path)
                continue
            date = row["datetime"][:8]
            records.append(
                DatasetRecord(
                    path=str(path.resolve()),
                    camera_id=row["camera"],
                    session_id=date,
                    roi_id=row["slot_id"],
                    label="OCCUPIED" if row["occupancy"] == "1" else "FREE",
                    timestamp=row["datetime"],
                    group=f"{row['camera']}:{date}",
                )
            )
    return records, missing


def _patch_relative_path(image_url: str) -> tuple[str, Path]:
    parts = PurePosixPath(image_url).parts
    if not parts or parts[0] not in {"CNRPark", "CNR-EXT"}:
        raise ValueError(f"unexpected image_url: {image_url}")
    return parts[0], Path(*parts[1:])


if __name__ == "__main__":
    raise SystemExit(main())
