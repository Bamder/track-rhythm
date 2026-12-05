"""Prepare raw sources into data/train + manifests."""

from __future__ import annotations

import json
import sys

from ..paths import RAW_ROOT
from ..sources.ami import prepare_ami
from ..sources.hagrid import prepare_hagrid
from ..sources.ipn import prepare_ipn
from ..sources.negatives import prepare_negatives

DEFAULT_HAGRID = RAW_ROOT / "hagrid-sample" / "hagrid-sample-30k-384p"


def _run_hagrid(args):
    return prepare_hagrid(
        args.hagrid,
        train_limit=args.train,
        val_limit=args.val,
        seed=args.seed,
        force=args.force,
    )


def _run_ipn(args):
    return prepare_ipn(
        force=args.force,
        download=args.download,
        skip_export=args.skip_export,
        repeat=args.repeat,
        val_fraction=args.val_fraction,
        seed=args.seed,
    )


def _run_ami(args):
    return prepare_ami(
        force=args.force,
        skip_export=args.skip_export,
        val_fraction=args.val_fraction,
        seed=args.seed,
    )


def _run_negatives(args):
    return prepare_negatives(
        force=args.force,
        skip_export=args.skip_export,
        lfw_count=args.lfw,
        coco_count=args.coco,
        val_fraction=args.val_fraction,
        seed=args.seed,
    )


def cmd_prepare(args) -> int:
    try:
        if args.source == "hagrid-sample":
            counts = _run_hagrid(args)
        elif args.source == "ipn":
            counts = _run_ipn(args)
        elif args.source == "ami":
            counts = _run_ami(args)
        elif args.source == "negatives":
            counts = _run_negatives(args)
        elif args.source == "all":
            counts = {}
            counts["negatives"] = _run_negatives(args)
            counts["ami"] = _run_ami(args)
            counts["ipn"] = _run_ipn(args)
            counts["hagrid-sample"] = _run_hagrid(args)
        else:
            print(f"error: unsupported source: {args.source}", file=sys.stderr)
            return 2
    except (OSError, ValueError, RuntimeError, ImportError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(counts, indent=2))
    return 0
