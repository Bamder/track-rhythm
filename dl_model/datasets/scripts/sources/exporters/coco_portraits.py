"""Cut upper-body portrait backgrounds from COCO val2017 keypoints.

The person's own elbows/wrists are excluded, so the background contains a
head and torso but no real hands for the synthetic hands to collide with.

Run:
    python DevTools/make_portraits.py
"""

import argparse
import json
import math

from pathlib import Path

import cv2

from dl_model.datasets.scripts.paths import RAW_ROOT

COCO = RAW_ROOT / "backgrounds" / "coco"
OUTPUT = RAW_ROOT / "backgrounds" / "coco_portraits"
SIZE = 512


def point(keypoints, index):

    x, y, visible = keypoints[3 * index:3 * index + 3]
    return (x, y) if visible > 0 else None


def main():

    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=3000)
    args = parser.parse_args()

    data = json.loads(
        (COCO / "annotations" / "person_keypoints_val2017.json").read_text(encoding="utf-8")
    )
    images = {item["id"]: item for item in data["images"]}

    OUTPUT.mkdir(parents=True, exist_ok=True)

    saved = 0
    records = []

    for annotation in data["annotations"]:

        keypoints = annotation["keypoints"]
        nose = point(keypoints, 0)
        left_shoulder = point(keypoints, 5)
        right_shoulder = point(keypoints, 6)

        if left_shoulder is None or right_shoulder is None:
            continue

        shoulder_width = math.dist(left_shoulder, right_shoulder)
        if shoulder_width < 30:
            continue

        head = nose or point(keypoints, 1) or point(keypoints, 2)
        if head is None:
            continue

        hands = [
            point(keypoints, 7), point(keypoints, 8),
            point(keypoints, 9), point(keypoints, 10),
        ]

        center_x = (left_shoulder[0] + right_shoulder[0]) / 2
        center_y = head[1] + 0.25 * shoulder_width
        side = 3.4 * shoulder_width

        left = int(center_x - side / 2)
        right = int(center_x + side / 2)
        top = int(center_y - side / 2)
        bottom = int(center_y + side / 2)

        if any(
            hand is not None and left <= hand[0] <= right and top <= hand[1] <= bottom
            for hand in hands
        ):
            continue

        image_info = images[annotation["image_id"]]
        image = cv2.imread(str(COCO / "val2017" / image_info["file_name"]))
        if image is None:
            continue

        height, width = image.shape[:2]
        left = max(0, left)
        top = max(0, top)
        right = min(width, right)
        bottom = min(height, bottom)

        if right - left < 100 or bottom - top < 100:
            continue

        crop = image[top:bottom, left:right]
        crop = cv2.resize(crop, (SIZE, SIZE))
        cv2.imwrite(str(OUTPUT / f"{saved:05d}.jpg"), crop)

        records.append({
            "file": f"{saved:05d}.jpg",
            "source": image_info["file_name"],
            "person_box": [left, top, right, bottom],
        })
        saved += 1

        if saved >= args.limit:
            break

    (OUTPUT / "meta.json").write_text(json.dumps(records, indent=2), encoding="utf-8")
    print(f"saved {saved} portraits to {OUTPUT}")


if __name__ == "__main__":
    main()
