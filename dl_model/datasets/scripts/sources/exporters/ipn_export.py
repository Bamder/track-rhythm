"""Export IPN Hand frames, hand boxes and hard negatives.

Uses the manually corrected IPN HandS landmarks with a per-video frame offset
estimated against the video.  Only single-person videos from the official
train split are used; the official test split stays out.

Output:
    data/enhance/ipn_hand/
        images/          full frames with 1-2 hands
        negatives/       full frames without hands
        hand_crops/      hand positives for the gate
        hard_crops/      non-hand regions for the gate
        labels.jsonl
        negatives.jsonl
        hand_crops.jsonl
        hard_crops.jsonl
        preview.jpg

Run:
    python DevTools/estimate_ipn_offsets.py   # once
    python DevTools/export_ipn_hand.py
"""

import argparse
import csv
import json
import os
import random
import sys

from pathlib import Path

os.environ.setdefault("GLOG_minloglevel", "2")
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")

import cv2
import mediapipe as mp  # type: ignore[import-untyped]
import numpy as np
from mediapipe.tasks import python as mp_python  # type: ignore[import-untyped]
from mediapipe.tasks.python import vision  # type: ignore[import-untyped]

from dl_model.datasets.scripts.paths import DATA_ROOT, RAW_ROOT

RAW = RAW_ROOT / "ipn_hand"
DATA = DATA_ROOT
OUTPUT = DATA / "enhance" / "ipn_hand"

VIDEOS = RAW / "videos" / "videos"
LANDMARKS = RAW / "hand_landmarks" / "landmarks_gt"
METADATA = RAW / "downloads" / "annotations" / "metadata.csv"
SPLITS = RAW / "hands_annotations" / "splits"
OFFSETS = RAW / "offsets.json"
YUNET = RAW_ROOT / "models" / "face_detection_yunet_2023mar.onnx"
HAND_MODEL = RAW_ROOT / "models" / "hand_landmarker.task"

MIN_SIDE = 0.03
MAX_AREA = 0.5
HAND_PADDING = 1.5


def read_videos():

    rows = list(csv.DictReader(METADATA.open(encoding="utf-8")))
    train = set((SPLITS / "train_list.txt").read_text(encoding="utf-8").split())

    return sorted(
        row["Video Name"]
        for row in rows
        if row["Video Name"] in train and row["People in Scene"] == "Single"
    )


def read_offsets():

    if not OFFSETS.is_file():
        return {}
    return json.loads(OFFSETS.read_text(encoding="utf-8"))


def choose_evenly(items, count):

    if len(items) <= count:
        return list(items)

    step = len(items) / count
    return [items[min(len(items) - 1, int(index * step))] for index in range(count)]


def frame_index(key):

    return int(key.rsplit("_", 1)[1].split(".")[0])


def hand_boxes(record):

    hands = []

    for hand in record.get("hand_landmarks") or []:

        points = hand["landmarks"]
        xs = [points[str(index)][0] for index in range(21)]
        ys = [points[str(index)][1] for index in range(21)]

        x1, x2 = min(xs), max(xs)
        y1, y2 = min(ys), max(ys)
        box_width = x2 - x1
        box_height = y2 - y1

        if box_width < MIN_SIDE or box_height < MIN_SIDE:
            continue
        if box_width * box_height > MAX_AREA:
            continue

        center_x = (x1 + x2) / 2
        center_y = (y1 + y2) / 2
        if not (0 <= center_x <= 1 and 0 <= center_y <= 1):
            continue

        pad_x = box_width * 0.08
        pad_y = box_height * 0.08
        x1 = max(0.0, x1 - pad_x)
        y1 = max(0.0, y1 - pad_y)
        x2 = min(1.0, x2 + pad_x)
        y2 = min(1.0, y2 + pad_y)

        hands.append({
            "bbox": [x1, y1, x2, y2],
            "side": "left" if center_x < 0.5 else "right",
        })

    if len(hands) == 2 and hands[0]["side"] == hands[1]["side"]:
        return []

    return hands


def face_boxes(detector, frame):

    height, width = frame.shape[:2]
    detector.setInputSize((width, height))
    _, faces = detector.detect(frame)

    boxes = []
    if faces is not None:
        for row in faces:
            x, y, w, h = (float(value) for value in row[:4])
            if w * h / (width * height) < 0.01:
                continue
            pad_x = 0.1 * w
            pad_y = 0.1 * h
            boxes.append((
                max(0.0, (x - pad_x) / width),
                max(0.0, (y - pad_y) / height),
                min(1.0, (x + w + pad_x) / width),
                min(1.0, (y + h + pad_y) / height),
            ))
    return boxes


def safe_frame(hands, boxes):

    for hand in hands:
        x1, y1, x2, y2 = hand["bbox"]
        if (x2 - x1) * (y2 - y1) > 0.2:
            return False

        for fx1, fy1, fx2, fy2 in boxes:
            ix1, iy1 = max(x1, fx1), max(y1, fy1)
            ix2, iy2 = min(x2, fx2), min(y2, fy2)
            if ix2 > ix1 and iy2 > iy1:
                inter = (ix2 - ix1) * (iy2 - iy1)
                if inter / ((x2 - x1) * (y2 - y1)) > 0.02:
                    return False

        center_x = (x1 + x2) / 2
        center_y = (y1 + y2) / 2
        if 0.25 < center_x < 0.75 and center_y < 0.45:
            return False

    return True


def make_hand_detector():

    options = vision.HandLandmarkerOptions(
        base_options=mp_python.BaseOptions(model_asset_path=str(HAND_MODEL)),
        running_mode=vision.RunningMode.IMAGE,
        num_hands=2,
        min_hand_detection_confidence=0.3,
    )
    return vision.HandLandmarker.create_from_options(options)


def mediapipe_boxes(detector, frame):

    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    result = detector.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb))

    boxes = []
    for hand in result.hand_landmarks:
        xs = [point.x for point in hand]
        ys = [point.y for point in hand]
        boxes.append((min(xs), min(ys), max(xs), max(ys)))
    return boxes


def box_iou(first, second):

    x1 = max(first[0], second[0])
    y1 = max(first[1], second[1])
    x2 = min(first[2], second[2])
    y2 = min(first[3], second[3])

    if x2 <= x1 or y2 <= y1:
        return 0.0

    intersection = (x2 - x1) * (y2 - y1)
    first_area = (first[2] - first[0]) * (first[3] - first[1])
    second_area = (second[2] - second[0]) * (second[3] - second[1])
    return intersection / (first_area + second_area - intersection)


def agrees(hands, detected):

    for hand in hands:
        score = max((box_iou(hand["bbox"], box) for box in detected), default=0.0)
        if score < 0.4:
            return False
    return True


def crop_pixels(frame, bbox, padding=HAND_PADDING, size=128):

    height, width = frame.shape[:2]
    x1, y1, x2, y2 = bbox

    center_x = (x1 + x2) / 2
    center_y = (y1 + y2) / 2
    side = max(x2 - x1, y2 - y1) * padding

    left = max(0, int((center_x - side / 2) * width))
    top = max(0, int((center_y - side / 2) * height))
    right = min(width, int((center_x + side / 2) * width))
    bottom = min(height, int((center_y + side / 2) * height))

    if right - left < 16 or bottom - top < 16:
        return None

    crop = frame[top:bottom, left:right]
    return cv2.resize(crop, (size, size), interpolation=cv2.INTER_AREA)


def overlap(first, second):

    x1 = max(first[0], second[0])
    y1 = max(first[1], second[1])
    x2 = min(first[2], second[2])
    y2 = min(first[3], second[3])

    if x2 <= x1 or y2 <= y1:
        return 0.0

    return (x2 - x1) * (y2 - y1)


def sample_hard_crop(frame, hands, rng):

    height, width = frame.shape[:2]
    hand_pixels = [
        (hand["bbox"][0] * width, hand["bbox"][1] * height,
         hand["bbox"][2] * width, hand["bbox"][3] * height)
        for hand in hands
    ]

    for _ in range(30):

        side = rng.uniform(0.22, 0.6) * min(width, height)
        left = rng.uniform(0, width - side)
        top = rng.uniform(0, height - side)
        box = (left, top, left + side, top + side)

        area = side * side
        if any(overlap(box, hand) / area > 0.02 for hand in hand_pixels):
            continue

        crop = frame[int(top):int(top + side), int(left):int(left + side)]
        if crop.size == 0 or float(crop.std()) < 8:
            continue

        return cv2.resize(crop, (128, 128), interpolation=cv2.INTER_AREA)

    return None


def read_frame(capture, index):

    capture.set(cv2.CAP_PROP_POS_FRAMES, index - 1)
    ok, frame = capture.read()
    return frame if ok else None


def preview(records, output):

    step = max(1, len(records) // 12)
    tiles = []

    for record in records[::step][:12]:
        image = cv2.imread(str(DATA / record["file"]))
        if image is None:
            continue
        image = cv2.resize(image, (320, 240))
        for hand in record["hands"]:
            x1, y1, x2, y2 = hand["bbox"]
            cv2.rectangle(
                image,
                (int(x1 * 320), int(y1 * 240)),
                (int(x2 * 320), int(y2 * 240)),
                (0, 255, 0), 2,
            )
        cv2.putText(
            image, record["video"][:22], (5, 20),
            cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 0), 1,
        )
        tiles.append(image)

    if not tiles:
        return

    canvas = np.zeros((3 * 240, 4 * 320, 3), np.uint8)
    for index, tile in enumerate(tiles):
        row, column = divmod(index, 4)
        canvas[row * 240:(row + 1) * 240, column * 320:(column + 1) * 320] = tile
    cv2.imwrite(str(output / "preview.jpg"), canvas)


def main():

    parser = argparse.ArgumentParser()
    parser.add_argument("--per-video", type=int, default=18)
    parser.add_argument("--negatives-per-video", type=int, default=5)
    parser.add_argument("--hard-crops-per-frame", type=int, default=2)
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()

    random.seed(args.seed)
    rng = random.Random(args.seed)

    for name in ("images", "negatives", "hand_crops", "hard_crops"):
        directory = OUTPUT / name
        directory.mkdir(parents=True, exist_ok=True)
        for path in directory.glob("*.jpg"):
            path.unlink()

    videos = read_videos()
    offsets = read_offsets()
    face_detector = cv2.FaceDetectorYN.create(str(YUNET), "", (640, 480), 0.6, 0.3, 50)
    hand_detector = make_hand_detector()
    print(f"* videos {len(videos)}")

    positive_records = []
    negative_records = []
    hand_records = []
    hard_records = []
    next_image = 0
    next_negative = 0
    next_hand = 0
    next_hard = 0

    for video_index, video in enumerate(videos):

        if video_index % 20 == 0:
            print(f"* {video_index}/{len(videos)}")

        data = json.loads((LANDMARKS / f"{video}.json").read_text(encoding="utf-8"))
        offset = int(offsets.get(video, {}).get("offset", 0))

        capture = cv2.VideoCapture(str(VIDEOS / f"{video}.avi"))
        if not capture.isOpened():
            print(f"  skipped {video}")
            continue

        frame_count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
        positives = []
        negatives = []

        for key, record in data.items():
            index = frame_index(key) - offset
            if not (1 <= index <= frame_count):
                continue
            if record.get("hand_landmarks"):
                hands = hand_boxes(record)
                if hands:
                    positives.append((index, hands))
            else:
                negatives.append(index)

        selected_positives = choose_evenly(positives, args.per_video)
        selected_negatives = choose_evenly(negatives, args.negatives_per_video)

        for index, hands in selected_positives:

            frame = read_frame(capture, index)
            if frame is None:
                continue

            if not safe_frame(hands, face_boxes(face_detector, frame)):
                continue
            if not agrees(hands, mediapipe_boxes(hand_detector, frame)):
                continue

            stem = f"{next_image:05d}"
            cv2.imwrite(
                str(OUTPUT / "images" / f"{stem}.jpg"),
                frame,
                [cv2.IMWRITE_JPEG_QUALITY, 92],
            )

            positive_records.append({
                "file": f"enhance/ipn_hand/images/{stem}.jpg",
                "hands": hands,
                "source": "ipn",
                "video": video,
                "frame": index,
            })
            next_image += 1

            for hand_index, hand in enumerate(hands):
                crop = crop_pixels(frame, hand["bbox"])
                if crop is None:
                    continue
                hand_stem = f"{next_hand:05d}_{hand_index}"
                cv2.imwrite(
                    str(OUTPUT / "hand_crops" / f"{hand_stem}.jpg"),
                    crop,
                    [cv2.IMWRITE_JPEG_QUALITY, 92],
                )
                hand_records.append({
                    "file": f"enhance/ipn_hand/hand_crops/{hand_stem}.jpg",
                    "source": "ipn",
                    "video": video,
                    "frame": index,
                })
                next_hand += 1

            for crop_index in range(args.hard_crops_per_frame):
                crop = sample_hard_crop(frame, hands, rng)
                if crop is None:
                    continue
                hard_stem = f"{next_hard:05d}_{crop_index}"
                cv2.imwrite(
                    str(OUTPUT / "hard_crops" / f"{hard_stem}.jpg"),
                    crop,
                    [cv2.IMWRITE_JPEG_QUALITY, 92],
                )
                hard_records.append({
                    "file": f"enhance/ipn_hand/hard_crops/{hard_stem}.jpg",
                    "source": "ipn",
                    "video": video,
                    "frame": index,
                })
                next_hard += 1

        for index in selected_negatives:

            frame = read_frame(capture, index)
            if frame is None:
                continue

            stem = f"{next_negative:05d}"
            cv2.imwrite(
                str(OUTPUT / "negatives" / f"{stem}.jpg"),
                frame,
                [cv2.IMWRITE_JPEG_QUALITY, 92],
            )
            negative_records.append({
                "file": f"enhance/ipn_hand/negatives/{stem}.jpg",
                "hands": [],
                "source": "ipn_negative",
                "video": video,
                "frame": index,
            })
            next_negative += 1

        capture.release()

    for name, records in (
        ("labels.jsonl", positive_records),
        ("negatives.jsonl", negative_records),
        ("hand_crops.jsonl", hand_records),
        ("hard_crops.jsonl", hard_records),
    ):
        (OUTPUT / name).write_text(
            "\n".join(json.dumps(record) for record in records),
            encoding="utf-8",
        )

    preview(positive_records, OUTPUT)

    print(
        f"* frames {len(positive_records)} | negatives {len(negative_records)} | "
        f"hand crops {len(hand_records)} | hard crops {len(hard_records)}"
    )


if __name__ == "__main__":
    main()
