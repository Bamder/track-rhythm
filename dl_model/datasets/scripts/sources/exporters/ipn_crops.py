"""Build hand-centric crops from the filtered IPN Hand frames.

Each output image contains one hand with a 2.2x context window.  This keeps the
webcam/desk style while removing the face and most of the body context.

Output:
    data/enhance/ipn_hand_crop/
        images/
        labels.jsonl
        preview.jpg

Run:
    python DevTools/export_ipn_hand_crops.py
"""

import argparse
import json
import random

from pathlib import Path

import cv2
import numpy as np

from dl_model.datasets.scripts.paths import DATA_ROOT

DATA = DATA_ROOT
SOURCE = DATA / "enhance" / "ipn_hand"
OUTPUT = DATA / "enhance" / "ipn_hand_crop"

SIZE = 384
CONTEXT = 2.2


def crop_hand(frame, bbox):

    height, width = frame.shape[:2]
    x1, y1, x2, y2 = bbox

    center_x = (x1 + x2) / 2
    center_y = (y1 + y2) / 2
    side = max(x2 - x1, y2 - y1) * CONTEXT
    side = max(side, 24 / min(width, height))

    left = center_x * width - side * width / 2
    top = center_y * height - side * height / 2
    right = left + side * width
    bottom = top + side * height

    left = max(0, left)
    top = max(0, top)
    right = min(width, right)
    bottom = min(height, bottom)

    if right - left < 24 or bottom - top < 24:
        return None, None

    crop = frame[int(top):int(bottom), int(left):int(right)]
    if crop.size == 0:
        return None, None

    crop = cv2.resize(crop, (SIZE, SIZE), interpolation=cv2.INTER_AREA)

    new_x1 = (x1 * width - left) / (right - left)
    new_y1 = (y1 * height - top) / (bottom - top)
    new_x2 = (x2 * width - left) / (right - left)
    new_y2 = (y2 * height - top) / (bottom - top)

    return crop, [
        max(0.0, new_x1),
        max(0.0, new_y1),
        min(1.0, new_x2),
        min(1.0, new_y2),
    ]


def preview(records, output):

    step = max(1, len(records) // 12)
    tiles = []

    for record in records[::step][:12]:
        image = cv2.imread(str(DATA / record["file"]))
        if image is None:
            continue
        image = cv2.resize(image, (160, 160))
        x1, y1, x2, y2 = record["hands"][0]["bbox"]
        cv2.rectangle(
            image,
            (int(x1 * 160), int(y1 * 160)),
            (int(x2 * 160), int(y2 * 160)),
            (0, 255, 0), 2,
        )
        cv2.putText(
            image, record["video"][:18], (3, 14),
            cv2.FONT_HERSHEY_SIMPLEX, 0.35, (0, 255, 0), 1,
        )
        tiles.append(image)

    if not tiles:
        return

    canvas = np.zeros((3 * 160, 4 * 160, 3), np.uint8)
    for index, tile in enumerate(tiles):
        row, column = divmod(index, 4)
        canvas[row * 160:(row + 1) * 160, column * 160:(column + 1) * 160] = tile
    cv2.imwrite(str(output / "preview.jpg"), canvas)


def main():

    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()

    random.seed(args.seed)

    images = OUTPUT / "images"
    images.mkdir(parents=True, exist_ok=True)
    for path in images.glob("*.jpg"):
        path.unlink()

    records = [
        json.loads(line)
        for line in (SOURCE / "labels.jsonl").read_text(encoding="utf-8").splitlines()
    ]

    output_records = []

    for record in records:

        frame = cv2.imread(str(DATA / record["file"]))
        if frame is None:
            continue

        for hand in record["hands"]:

            crop, bbox = crop_hand(frame, hand["bbox"])
            if crop is None or bbox is None:
                continue

            stem = f"{len(output_records):05d}"
            cv2.imwrite(
                str(images / f"{stem}.jpg"),
                crop,
                [cv2.IMWRITE_JPEG_QUALITY, 92],
            )

            output_records.append({
                "file": f"enhance/ipn_hand_crop/images/{stem}.jpg",
                "hands": [{
                    "bbox": bbox,
                    "side": hand["side"],
                }],
                "source": "ipn_crop",
                "video": record["video"],
                "frame": record["frame"],
            })

    (OUTPUT / "labels.jsonl").write_text(
        "\n".join(json.dumps(record) for record in output_records),
        encoding="utf-8",
    )
    preview(output_records, OUTPUT)
    print(f"saved {len(output_records)} hand-centric crops")


if __name__ == "__main__":
    main()
