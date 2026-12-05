"""Estimate the video-vs-landmark frame offset for each IPN Hand video."""

import csv
import json
import os
from pathlib import Path

os.environ.setdefault("GLOG_minloglevel", "2")
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")

import cv2
import mediapipe as mp  # type: ignore[import-untyped]
import numpy as np
from mediapipe.tasks import python as mp_python  # type: ignore[import-untyped]
from mediapipe.tasks.python import vision  # type: ignore[import-untyped]

from dl_model.datasets.scripts.paths import RAW_ROOT

ROOT = RAW_ROOT / "ipn_hand"
MODEL = RAW_ROOT / "models" / "hand_landmarker.task"
METADATA = ROOT / "downloads" / "annotations" / "metadata.csv"
SPLITS = ROOT / "hands_annotations" / "splits"
OUTPUT = ROOT / "offsets.json"

_detector = None


def get_detector():
    global _detector
    if _detector is None:
        options = vision.HandLandmarkerOptions(
            base_options=mp_python.BaseOptions(model_asset_path=str(MODEL)),
            running_mode=vision.RunningMode.IMAGE,
            num_hands=2,
            min_hand_detection_confidence=0.3,
        )
        _detector = vision.HandLandmarker.create_from_options(options)
    return _detector


def read_videos():
    rows = list(csv.DictReader(METADATA.open(encoding="utf-8")))
    train = set((SPLITS / "train_list.txt").read_text(encoding="utf-8").split())
    return sorted(
        row["Video Name"]
        for row in rows
        if row["Video Name"] in train and row["People in Scene"] == "Single"
    )


def iou(a, b):
    ix1, iy1 = max(a[0], b[0]), max(a[1], b[1])
    ix2, iy2 = min(a[2], b[2]), min(a[3], b[3])
    if ix2 <= ix1 or iy2 <= iy1:
        return 0.0
    inter = (ix2 - ix1) * (iy2 - iy1)
    area_a = (a[2] - a[0]) * (a[3] - a[1])
    area_b = (b[2] - b[0]) * (b[3] - b[1])
    return inter / (area_a + area_b - inter)


def landmark_boxes(data, name, index):
    record = data.get(f"{name}_{index:06d}.jpg")
    if not record:
        return []
    boxes = []
    for hand in record.get("hand_landmarks") or []:
        points = hand["landmarks"]
        xs = [points[str(i)][0] for i in range(21)]
        ys = [points[str(i)][1] for i in range(21)]
        boxes.append((min(xs), min(ys), max(xs), max(ys)))
    return boxes


def estimate(name):
    data = json.loads((ROOT / "hand_landmarks" / "landmarks_gt" / f"{name}.json").read_text(encoding="utf-8"))
    with_hands = [key for key, value in data.items() if value.get("hand_landmarks")]
    if not with_hands:
        return {"offset": 0, "score": 0.0}
    step = max(1, len(with_hands) // 12)
    sample = with_hands[::step][:12]

    cap = cv2.VideoCapture(str(ROOT / "videos" / "videos" / f"{name}.avi"))
    detections = {}
    for key in sample:
        index = int(key.rsplit("_", 1)[1].split(".")[0])
        cap.set(cv2.CAP_PROP_POS_FRAMES, index - 1)
        ok, frame = cap.read()
        if not ok:
            continue
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        result = get_detector().detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb))
        boxes = []
        for hand in result.hand_landmarks:
            xs = [point.x for point in hand]
            ys = [point.y for point in hand]
            boxes.append((min(xs), min(ys), max(xs), max(ys)))
        detections[index] = boxes
    cap.release()

    scores = {}
    for offset in range(-20, 31):
        values = []
        for index, boxes in detections.items():
            ref = landmark_boxes(data, name, index + offset)
            if boxes and ref:
                values.append(max(iou(box, other) for box in boxes for other in ref))
        scores[offset] = float(np.mean(values)) if values else 0.0

    best = max(scores, key=lambda offset: scores[offset])
    return {"offset": int(best), "score": round(scores[best], 4), "zero": round(scores[0], 4)}


def main():
    videos = read_videos()
    result = {}
    for index, video in enumerate(videos):
        result[video] = estimate(video)
        print(video, result[video])
        if index % 10 == 0:
            print(f"* {index}/{len(videos)}")
    OUTPUT.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print("saved", OUTPUT)


if __name__ == "__main__":
    main()
