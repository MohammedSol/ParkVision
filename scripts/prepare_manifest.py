"""Validate and group-split a parking crop manifest."""

import argparse

from parkvision.evaluation import load_manifest, save_manifest, split_records


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="raw JSON manifest")
    parser.add_argument("output", help="split JSON manifest")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--train-ratio", type=float, default=0.7)
    parser.add_argument("--validation-ratio", type=float, default=0.15)
    parser.add_argument("--test-ratio", type=float, default=0.15)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    records = load_manifest(args.input)
    split = split_records(
        records,
        ratios=(args.train_ratio, args.validation_ratio, args.test_ratio),
        seed=args.seed,
    )
    save_manifest(args.output, split)
    counts = {
        name: sum(record.split == name for record in split)
        for name in ("train", "validation", "test")
    }
    print(f"records={len(split)} splits={counts}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
