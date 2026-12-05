"""Command-line entry for dataset operations."""

from __future__ import annotations

import argparse

from pathlib import Path

from .commands.build import cmd_build
from .commands.download import DATASETS, cmd_download
from .commands.prepare import DEFAULT_HAGRID, cmd_prepare
from .commands.preview import cmd_preview
from .paths import DATASET_ROOT, PREVIEW_DIR, TRAIN_ROOT


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m dl_model.datasets.online_datasets",
        description="Download, prepare, build, or preview the hand dataset.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    prepare = sub.add_parser("prepare", help="Materialize a raw dataset into data/train.")
    prepare.add_argument(
        "source",
        choices=("hagrid-sample", "ipn", "ami", "negatives", "all"),
    )
    prepare.add_argument("--hagrid", type=Path, default=DEFAULT_HAGRID)
    prepare.add_argument("--train", type=int, default=10_000)
    prepare.add_argument("--val", type=int, default=1_000)
    prepare.add_argument("--download", action="store_true", help="Run the IPN downloader.")
    prepare.add_argument("--skip-export", action="store_true")
    prepare.add_argument("--repeat", type=int, default=5)
    prepare.add_argument("--lfw", type=int, default=1_000)
    prepare.add_argument("--coco", type=int, default=324)
    prepare.add_argument("--val-fraction", type=float, default=0.1)
    prepare.add_argument("--seed", type=int, default=0)
    prepare.add_argument("--force", action="store_true", help="Replace existing data.")
    prepare.set_defaults(func=cmd_prepare)

    build = sub.add_parser("build", help="Build the YOLO hand dataset from manifests.")
    build.add_argument("--data-root", type=Path, default=TRAIN_ROOT)
    build.add_argument("--output", type=Path, default=DATASET_ROOT)
    build.add_argument("--force", action="store_true", help="Replace existing output.")
    build.set_defaults(func=cmd_build)

    download = sub.add_parser("download", help="Download and extract raw datasets.")
    download.add_argument("--list", action="store_true", help="List known datasets.")
    download.add_argument("dataset", nargs="?", choices=sorted(DATASETS), default=None)
    download.add_argument(
        "--dataset",
        dest="dataset_option",
        choices=sorted(DATASETS),
        default=None,
        help=argparse.SUPPRESS,
    )
    download.add_argument("--dest", type=Path, default=None)
    download.add_argument("--url", default=None, help="Direct archive URL or local file.")
    download.add_argument("--sha256", default=None)
    download.add_argument("--yes", action="store_true", help="Skip confirmation.")
    download.add_argument("--force", action="store_true", help="Replace destination.")
    download.add_argument("--no-extract", action="store_true")
    download.add_argument("--keep-archive", action="store_true")
    download.add_argument("--dry-run", action="store_true")
    download.set_defaults(func=cmd_download)

    preview = sub.add_parser("preview", help="Export labelled preview images.")
    preview.add_argument("--count", type=int, default=8)
    preview.add_argument("--split", choices=("train", "val"), default="val")
    preview.add_argument("--dataset-root", type=Path, default=DATASET_ROOT)
    preview.add_argument("--output", type=Path, default=PREVIEW_DIR)
    preview.set_defaults(func=cmd_preview)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
