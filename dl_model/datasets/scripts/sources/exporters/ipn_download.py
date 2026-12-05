"""Download the IPN Hand videos, annotations, segmentation and landmarks.

Only the files needed for the hand-localizer enhancement set are fetched:
videos, annotations, hand segmentation, and IPN HandS landmarks.  Optical flow,
resized frame dumps, baseline models, and VERA-Hand are skipped.

Run:
    python DevTools/download_ipn_hand.py
"""

import argparse
import sys
import tarfile
import zipfile

from pathlib import Path

import gdown

from dl_model.datasets.scripts.paths import RAW_ROOT

RAW = RAW_ROOT / "ipn_hand"
DOWNLOADS = RAW / "downloads"

FILES = [
    ("annotations/Annot_List.txt", "1zFRngxukYnVPWqAm2isrOrSUfSe-Sfp3", 10_000),
    ("annotations/Annot_TestList.txt", "13fXL1r62yuVDn6P-QR7GYM4L7d5IdrZa", 10_000),
    ("annotations/Annot_TrainList.txt", "1Y6yIcckNonsRZmyD833oCLF-ndu3rvT7", 10_000),
    ("annotations/classIdx.txt", "1-3Ue2pMBQuEG26ggzDjdFuoW3akKS6Qq", 100),
    ("annotations/metadata.csv", "17d2lsFOJZ-R74PrkS83iO7xSV8ZDiwwT", 10_000),
    ("annotations/Video_TestList.txt", "1CK_wnCZz-O2nZ3IcXYo3uifxEQCtwYbU", 100),
    ("annotations/Video_TrainList.txt", "1hj8ERCfjzStMzNxfWnS1ywl0ExKvjT00", 100),
    ("videos/videos01.tgz", "1HylyDnApIRNMloREqvKYWWhB88q7Z1Cg", 500_000_000),
    ("videos/videos02.tgz", "1tqR2FF8OlXGmYACw3TSxyS6QGDit_s3a", 500_000_000),
    ("videos/videos03.tgz", "1Dk7l-jAAvNLlb0faypAco88XYLWPa9g_", 500_000_000),
    ("videos/videos04.tgz", "1x0mDr-QHQtDkfcQAm9bKdWBR7Lj3fLcV", 500_000_000),
    ("videos/videos05.tgz", "1PCjldH6hmVYV7EObPf-jtNWCtDK60o6n", 500_000_000),
    ("segment.tgz", "1qi5Hm56eUrXCzQVveb1yqFJq6uGQPMDj", 500_000_000),
    ("ipnHandS/IPN_HandS_annotations.zip", "1HybcqZqnNKZGgJJXCMjj6tLFbpsNP_a1", 50_000),
    ("ipnHandS/IPN_HandS_landmarks_GT.zip", "1pbCWxfzGZyexHe89lZtGgnHWfa958XJv", 500_000_000),
]


def download(name, file_id, min_size):

    path = DOWNLOADS / name
    path.parent.mkdir(parents=True, exist_ok=True)

    if path.is_file() and path.stat().st_size >= min_size:
        print(f"* exists {name}")
        return path

    print(f"* downloading {name}")
    result = gdown.download(
        id=file_id,
        output=str(path),
        quiet=False,
        use_cookies=False,
        resume=True,
        retries=5,
    )

    if result is None or not path.is_file() or path.stat().st_size < min_size:
        raise SystemExit(f"download failed: {name}")

    print(f"  {path.stat().st_size / (1 << 20):.1f} MB")
    return path


def extract_tar(archive, output):

    output.mkdir(parents=True, exist_ok=True)

    print(f"* extracting {archive.name} -> {output}")
    with tarfile.open(archive, "r:gz") as handle:
        handle.extractall(output)


def extract_zip(archive, output):

    output.mkdir(parents=True, exist_ok=True)
    marker = output / ".extracted"
    if marker.is_file():
        print(f"* exists {output}")
        return

    print(f"* extracting {archive.name} -> {output}")
    with zipfile.ZipFile(archive) as handle:
        handle.extractall(output)
    marker.touch()


def main():

    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-extract", action="store_true")
    args = parser.parse_args()

    DOWNLOADS.mkdir(parents=True, exist_ok=True)

    for name, file_id, min_size in FILES:
        download(name, file_id, min_size)

    if args.skip_extract:
        print(f"downloaded files are in {DOWNLOADS}")
        return

    video_marker = RAW / "videos" / ".extracted"
    if not video_marker.is_file():
        for index in range(1, 6):
            extract_tar(DOWNLOADS / "videos" / f"videos0{index}.tgz", RAW / "videos")
        video_marker.touch()

    segment_marker = RAW / "segmentation" / ".extracted"
    if not segment_marker.is_file():
        extract_tar(DOWNLOADS / "segment.tgz", RAW / "segmentation")
        segment_marker.touch()

    extract_zip(DOWNLOADS / "ipnHandS" / "IPN_HandS_annotations.zip", RAW / "hands_annotations")
    extract_zip(DOWNLOADS / "ipnHandS" / "IPN_HandS_landmarks_GT.zip", RAW / "hand_landmarks")

    print(f"done: {RAW}")


if __name__ == "__main__":
    main()
