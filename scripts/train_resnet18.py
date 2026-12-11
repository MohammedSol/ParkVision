"""Train the ResNet18 occupancy head from a split crop manifest."""

import argparse

from parkvision.evaluation import load_manifest
from parkvision.models import train_resnet18


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", help="split JSON manifest")
    parser.add_argument("--output", default="models/resnet18-occupancy.ckpt")
    parser.add_argument("--epochs", type=int, default=1)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--learning-rate", type=float, default=1e-3)
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--mlflow-uri")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    metrics = train_resnet18(
        load_manifest(args.manifest),
        args.output,
        epochs=args.epochs,
        batch_size=args.batch_size,
        learning_rate=args.learning_rate,
        device=args.device,
        mlflow_uri=args.mlflow_uri,
    )
    print(f"checkpoint={args.output} metrics={metrics}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
