"""Fetch single-person meeting negatives from the AMI corpus.

The frames are used only as negative examples for the hand localizer and the
second-stage gate.  They are not redistributed with this repository.

Run:
    python DevTools/fetch_livestream_negatives.py

The script downloads the low-resolution close-up cameras of a few AMI
meetings, keeps frames with exactly one clearly visible face and no detected
hands, and writes them under
``dl_model/datasets/hand_boxes_clear/data/enhance/negatives_livestream``.
"""

import argparse
import json
import os
import random
import time
import urllib.error
import urllib.request

from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

os.environ.setdefault("GLOG_minloglevel", "2")
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")

import cv2
import mediapipe as mp  # type: ignore[import-untyped]
import numpy as np
from mediapipe.tasks import python as mp_python  # type: ignore[import-untyped]
from mediapipe.tasks.python import vision  # type: ignore[import-untyped]

from dl_model.datasets.scripts.paths import DATA_ROOT, RAW_ROOT

DATA = DATA_ROOT
RAW = RAW_ROOT
MODELS = RAW / "models"

AMI = "https://groups.inf.ed.ac.uk/ami/AMICorpusMirror/amicorpus"
YUNET_URL = "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx"
HAND_URL = "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task"

MEETINGS = [
    "ES2002a",
    "ES2006a",
    "ES2010a",
    "ES2014a",
    "IS1001a",
    "IS1003a",
    "IS1006a",
    "TS3003a",
    "TS3008a",
    "TS3012a",
]


def fetch_file(url, path, min_size, magic=None):

    path.parent.mkdir(parents=True, exist_ok=True)

    if path.is_file() and path.stat().st_size >= min_size:
        if magic is None or path.read_bytes()[: len(magic)] == magic:
            return True

    part = path.with_suffix(path.suffix + ".part")

    for attempt in range(8):

        existing = part.stat().st_size if part.is_file() else 0
        headers = {"User-Agent": "hand-gesture-sensing-game/1.0"}

        if existing:
            headers["Range"] = f"bytes={existing}-"

        request = urllib.request.Request(url, headers=headers)

        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                append = response.status == 206 and existing > 0
                if not append:
                    existing = 0
                with part.open("ab" if append else "wb") as handle:
                    while True:
                        chunk = response.read(1 << 20)
                        if not chunk:
                            break
                        handle.write(chunk)

            if part.stat().st_size >= min_size:
                if magic is None or part.read_bytes()[: len(magic)] == magic:
                    part.replace(path)
                    return True

        except urllib.error.HTTPError as error:
            if error.code == 404:
                return False
            print(f"  retry {attempt + 1}: HTTP {error.code}")
        except Exception as error:
            print(f"  retry {attempt + 1}: {type(error).__name__} {error}")

        time.sleep(3 * (attempt + 1))

    return False


def ensure_models():

    yunet = MODELS / "face_detection_yunet_2023mar.onnx"
    hand = MODELS / "hand_landmarker.task"

    if not fetch_file(YUNET_URL, yunet, 100_000):
        raise SystemExit(f"could not download {yunet}")
    if not fetch_file(HAND_URL, hand, 1_000_000):
        raise SystemExit(f"could not download {hand}")

    return yunet, hand


def make_face_detector(path, width, height):

    return cv2.FaceDetectorYN.create(str(path), "", (width, height), 0.7, 0.3, 50)


def make_hand_detector(path):

    options = vision.HandLandmarkerOptions(
        base_options=mp_python.BaseOptions(model_asset_path=str(path)),
        running_mode=vision.RunningMode.IMAGE,
        num_hands=2,
        min_hand_detection_confidence=0.3,
    )

    return vision.HandLandmarker.create_from_options(options)


def hand_detected(landmarker, frame):

    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
    return len(landmarker.detect(image).hand_landmarks) > 0


def face_box(detector, frame):

    height, width = frame.shape[:2]
    detector.setInputSize((width, height))
    _, faces = detector.detect(frame)

    if faces is None or len(faces) != 1:
        return None

    row = faces[0]
    x, y, box_width, box_height = (float(value) for value in row[:4])
    score = float(row[-1])

    if score < 0.7:
        return None

    # Reject faces that are cut off, tiny, or fill most of the close-up.
    if x < 2 or y < 2 or x + box_width > width - 2 or y + box_height > height - 2:
        return None

    area = box_width * box_height / (width * height)
    if box_width < 55 or box_height < 55 or area < 0.02 or area > 0.45:
        return None

    return [x, y, box_width, box_height]


def quality_ok(frame):

    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    brightness = float(gray.mean())
    sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    return 35.0 <= brightness <= 220.0 and sharpness >= 35.0


def save_face_crop(frame, box, path):

    height, width = frame.shape[:2]
    x, y, box_width, box_height = box
    side = 1.7 * max(box_width, box_height)
    center_x = x + box_width / 2
    center_y = y + box_height / 2

    left = max(0, int(center_x - side / 2))
    top = max(0, int(center_y - side / 2))
    right = min(width, int(center_x + side / 2))
    bottom = min(height, int(center_y + side / 2))

    if right - left < 32 or bottom - top < 32:
        return False

    crop = frame[top:bottom, left:right]
    crop = cv2.resize(crop, (128, 128), interpolation=cv2.INTER_AREA)
    cv2.imwrite(str(path), crop, [cv2.IMWRITE_JPEG_QUALITY, 92])
    return True


def preview(records, output):

    step = max(1, len(records) // 12)
    tiles = []

    for record in records[::step][:12]:
        image = cv2.imread(str(DATA / record["file"]))
        if image is None:
            continue
        image = cv2.resize(image, (256, 210))
        x1, y1, x2, y2 = record["face"]
        height, width = image.shape[:2]
        cv2.rectangle(
            image,
            (int(x1 * width), int(y1 * height)),
            (int(x2 * width), int(y2 * height)),
            (0, 255, 0),
            2,
        )
        cv2.putText(
            image, record["video"], (5, 20),
            cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 0), 1,
        )
        tiles.append(image)

    if not tiles:
        return

    canvas = np.zeros((3 * 210, 4 * 256, 3), np.uint8)
    for index, tile in enumerate(tiles):
        row, column = divmod(index, 4)
        canvas[row * 210:(row + 1) * 210, column * 256:(column + 1) * 256] = tile
    cv2.imwrite(str(output / "preview.jpg"), canvas)


def select_balanced(records, target):

    groups = defaultdict(list)
    for record in records:
        groups[record["video"]].append(record)

    for group in groups.values():
        random.shuffle(group)

    selected = []
    names = sorted(groups)

    while len(selected) < target and any(groups[name] for name in names):
        for name in names:
            if groups[name] and len(selected) < target:
                selected.append(groups[name].pop())

    return selected


def main():

    parser = argparse.ArgumentParser()
    parser.add_argument("--meetings", nargs="+", default=MEETINGS)
    parser.add_argument("--cameras", nargs="+", type=int, default=[1, 2, 3, 4])
    parser.add_argument("--target", type=int, default=2000)
    parser.add_argument("--per-video", type=int, default=55)
    parser.add_argument("--step", type=int, default=50)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()

    random.seed(args.seed)

    output = DATA / "enhance" / "negatives_livestream"
    images = output / "images"
    crops = output / "face_crops"
    video_root = RAW / "livestream_ami"

    images.mkdir(parents=True, exist_ok=True)
    crops.mkdir(parents=True, exist_ok=True)

    for directory in (images, crops):
        for path in directory.glob("*.jpg"):
            path.unlink()

    yunet, hand_model = ensure_models()
    hand_detector = make_hand_detector(hand_model)

    records = []

    videos = []
    for meeting in args.meetings:
        for camera in args.cameras:
            name = f"{meeting}.Closeup{camera}"
            videos.append((
                name,
                video_root / meeting / f"{name}.avi",
                f"{AMI}/{meeting}/video/{name}.avi",
            ))

    print(f"* prefetching {len(videos)} videos with {args.workers} workers", flush=True)

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {
            pool.submit(fetch_file, url, path, 10_000_000, b"RIFF"): name
            for name, path, url in videos
        }
        for future in as_completed(futures):
            name = futures[future]
            print(f"* {'downloaded' if future.result() else 'missing'} {name}")

    for meeting in args.meetings:

        for camera in args.cameras:

            name = f"{meeting}.Closeup{camera}"
            video = video_root / meeting / f"{name}.avi"

            print(f"* {name}")

            if not video.is_file():
                print("  skipped (download)")
                continue

            capture = cv2.VideoCapture(str(video))
            if not capture.isOpened():
                print("  skipped (decode)")
                continue

            width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH) or 352)
            height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT) or 288)
            face_detector = make_face_detector(yunet, width, height)

            index = 0
            seen = 0
            kept = []

            while True:

                ok, frame = capture.read()
                if not ok:
                    break

                if index % args.step == 0 and quality_ok(frame):

                    box = face_box(face_detector, frame)

                    if box is not None and not hand_detected(hand_detector, frame):

                        seen += 1
                        item = (frame.copy(), box, index)

                        if len(kept) < args.per_video:
                            kept.append(item)
                        else:
                            slot = random.randint(0, seen - 1)
                            if slot < args.per_video:
                                kept[slot] = item

                index += 1

            capture.release()

            for frame, box, frame_index in kept:

                stem = f"tmp_{meeting}_c{camera}_{frame_index:06d}"
                image_path = images / f"{stem}.jpg"
                crop_path = crops / f"{stem}.jpg"

                if not save_face_crop(frame, box, crop_path):
                    continue

                cv2.imwrite(str(image_path), frame, [cv2.IMWRITE_JPEG_QUALITY, 92])

                x, y, box_width, box_height = box
                records.append({
                    "file": f"enhance/negatives_livestream/images/{stem}.jpg",
                    "face_crop": f"enhance/negatives_livestream/face_crops/{stem}.jpg",
                    "face": [
                        round(x / width, 5),
                        round(y / height, 5),
                        round((x + box_width) / width, 5),
                        round((y + box_height) / height, 5),
                    ],
                    "video": f"{meeting}/Closeup{camera}",
                    "frame": frame_index,
                    "source": "livestream",
                })

            print(f"  kept {len(kept)} | total {len(records)}")

    if len(records) > args.target:
        records = select_balanced(records, args.target)

    keep_files = {record["file"] for record in records}
    keep_crops = {record["face_crop"] for record in records}

    for path in images.glob("*.jpg"):
        if f"enhance/negatives_livestream/images/{path.name}" not in keep_files:
            path.unlink()

    for path in crops.glob("*.jpg"):
        if f"enhance/negatives_livestream/face_crops/{path.name}" not in keep_crops:
            path.unlink()

    final_records = []
    for index, record in enumerate(sorted(records, key=lambda item: (item["video"], item["frame"]))):

        old_image = images / Path(record["file"]).name
        old_crop = crops / Path(record["face_crop"]).name
        new_image = images / f"{index:05d}.jpg"
        new_crop = crops / f"{index:05d}.jpg"

        old_image.replace(new_image)
        old_crop.replace(new_crop)

        record = dict(record)
        record["file"] = f"enhance/negatives_livestream/images/{new_image.name}"
        record["face_crop"] = f"enhance/negatives_livestream/face_crops/{new_crop.name}"
        final_records.append(record)

    (output / "labels.jsonl").write_text(
        "\n".join(json.dumps(record) for record in final_records),
        encoding="utf-8",
    )

    preview(final_records, output)

    print(f"saved {len(final_records)} livestream negatives to {images}")
    print(f"saved {len(final_records)} face crops to {crops}")


if __name__ == "__main__":
    main()
