# Dataset scripts

Operation scripts for `dl_model/datasets/hand_boxes_clear/`.

The public entry point is still:

```bash
python -m dl_model.datasets.online_datasets <prepare|build|download|preview> ...
```

`online_datasets.py` is a thin import/CLI shim. Everything below lives here.

## Layout

```text
scripts/
  cli.py                    argparse entry
  paths.py                  shared paths
  common.py                 manifest IO, sampling, hard-link/copy helpers
  commands/
    download.py             direct/manual download + safe extraction
    prepare.py              prepare dispatcher
    build.py                manifests -> YOLO dataset
    preview.py              labelled preview images
  sources/
    hagrid.py               HaGRID ann -> data/train/hagrid
    ipn.py                  IPN HandS landmarks -> data/train/ipn
    ami.py                  AMI close-up -> livestream negatives
    negatives.py            LFW / COCO -> public negatives
    exporters/              reusable old DevTools pipeline (renamed)
      ipn_download.py       IPN raw downloader
      ipn_offsets.py        video/landmark offset estimation
      ipn_export.py         21 landmarks -> hand boxes + frames
      ipn_crops.py          optional hand-centric crops
      ami_fetch.py          AMI fetch + no-hand frame filter
      lfw_backgrounds.py    LFW parquet -> JPEG backgrounds
      coco_portraits.py     COCO val2017 -> portrait backgrounds
  requirements-dev.txt      optional exporter dependencies
```

## Source chain

- **HaGRID**: `prepare hagrid-sample --hagrid <root>`
- **IPN**: `prepare ipn --download` -> downloader, offsets, `ipn_export.py`,
  then materialize `data/enhance/ipn_hand` into `data/train/ipn`
- **AMI**: `prepare ami` -> `ami_fetch.py`, then materialize into
  `data/train/negatives/livestream`
- **LFW/COCO**: `prepare negatives` -> `lfw_backgrounds.py` /
  `coco_portraits.py`, then sample into `data/train/negatives/public`
- **All**: `prepare all --force`

Exporter dependencies are optional and live in `requirements-dev.txt`:

```bash
pip install -r dl_model/datasets/scripts/requirements-dev.txt
```

That file includes the root runtime requirements plus `gdown`, `mediapipe`,
`duckdb`, and `pyarrow`. The game runtime alone does not need those exporters.
