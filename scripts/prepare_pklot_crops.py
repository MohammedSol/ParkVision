"""Build the complete lazy crop manifest without repartitioning PKLot."""

import json
from collections import Counter
from dataclasses import asdict

from parkvision.evaluation.pklot import ROOT, crop_record, frames


def main():
    counts = Counter()
    crops = Counter()
    path = ROOT / "pklot-crops.json"
    if path.exists():
        raise FileExistsError(path)
    tmp = path.with_suffix(".partial")
    with tmp.open("x", encoding="utf8") as out:
        out.write('{"version":1,"records":[')
        sep = ""
        for frame in frames():
            split = frame["split"]
            counts[split] += 1
            for roi in frame["rois"]:
                out.write(sep + json.dumps(asdict(crop_record(frame, roi))))
                sep = ",\n"
                crops[split] += 1
        out.write("]}")
    print(counts, crops)
    if counts != {"train": 8465, "validation": 1339, "test": 2338}:
        raise ValueError("Unexpected PKLot partition sizes")
    tmp.rename(path)


if __name__ == "__main__":
    main()
