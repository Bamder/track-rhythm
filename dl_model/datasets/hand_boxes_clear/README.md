# hand_boxes_clear

Dataset package for the YOLOv8n single-class hand detector.

- `data/train/` holds the source frames, manifests, and the built YOLO dataset.
- `data/eval/` holds local camera recordings used only for evaluation and demos.
- `previews/` holds generated demo media; it is never training data.
- Training reads `data/train/yolo_hand/data.yaml`; the source folders below are
  only used when rebuilding that dataset.

## Script layout

`dl_model/datasets/online_datasets.py` is now only the import/CLI entry point.
The operation code lives under `dl_model/datasets/scripts/`:

```text
scripts/
  cli.py                    argparse entry
  paths.py                  shared paths
  common.py                 manifest IO, sampling, hard-link/copy helpers
  commands/
    download.py             direct/manual download + safe extraction
    prepare.py              prepare dispatcher
    build.py                manifest -> YOLO dataset
    preview.py              labelled preview export
  sources/
    hagrid.py               HaGRID annotations -> data/train/hagrid
    ipn.py                  IPN HandS landmarks -> data/train/ipn
    ami.py                  AMI close-up -> livestream negatives
    negatives.py            LFW / COCO -> public negatives
    exporters/              reusable old DevTools scripts
      ipn_download.py       IPN raw downloader
      ipn_offsets.py        video/landmark offset estimation
      ipn_export.py         21-point landmarks -> hand boxes + frames
      ipn_crops.py          optional hand-centric crops
      ami_fetch.py          AMI video fetch + no-hand frame filter
      lfw_backgrounds.py    LFW parquet -> JPEG backgrounds
      coco_portraits.py     COCO val2017 -> portrait backgrounds
```

`prepare ipn` keeps the original source chain: IPN videos + IPN HandS 21-point
landmarks, offset estimation, then `ipn_export.py` for boxes/frames. The
exporters need the optional dependencies in `scripts/requirements-dev.txt`.

## Where each dataset goes

Every training source is materialized under `data/train/` and flattened into
`data/train/yolo_hand/`. `train.py` reads only the built dataset.

| Source path | Source | Role | Train | Val | Destination |
|---|---|---|---:|---:|---|
| `data/train/hagrid/images/` | HaGRID (CC BY-SA 4.0) | Hand frames with boxes | 10,000 | 1,000 | `yolo_hand/images/{train,val}/hg_*.jpg` + labels |
| `data/train/ipn/images/` | IPN Hand (CC BY 4.0) | Hand frames with normalized hand boxes | 4,550 samples (910 unique frames) | 108 | `yolo_hand/images/{train,val}/ms_*.jpg` + labels |
| `data/train/ipn/negatives/` | IPN Hand | Frames without hands | 539 | 55 | `ms_*` images + empty labels |
| `data/train/negatives/public/coco_*` | COCO | Background negatives | 292 | 32 | `ms_*` images + empty labels |
| `data/train/negatives/public/lfw_*` | LFW | Background negatives | 900 | 100 | `ms_*` images + empty labels |
| `data/train/negatives/livestream/images/` | AMI close-up (CC BY 4.0) | Hard negatives | 1,791 | 209 | `ms_*` images + empty labels |
| `data/train/manifests/` | Built from all source rows | JSONL training index | 18,072 | 1,504 | Consumed by `build`; not copied as an image |
| `data/train/yolo_hand/` | Built from the manifests | Final YOLO dataset | 18,072 | 1,504 | Read by `train.py` through `data.yaml` |

`data/raw/` is only for downloaded raw archives. `prepare` materializes the
selected HaGRID frames into `data/train/hagrid/images/` and appends
`source: "hagrid"` rows to the manifests; `build` then reads manifests only.
All of `data/` is git-ignored; “raw” vs “processed” describes the pipeline
stage, not version control.

## Final YOLO composition

```text
data/train/yolo_hand/
  images/train/     18,072 images
    10,000 hg_*     HaGRID
     8,072 ms_*     manifests (IPN / IPN negatives / COCO / LFW / AMI)
  images/val/        1,504 images
     1,000 hg_*     HaGRID
       504 ms_*     manifests
  labels/train/      one YOLO label file per image
  labels/val/        one YOLO label file per image
  data.yaml          read by train.py by default
```

`train.py` uses this path by default:

```text
data/train/yolo_hand/data.yaml
```

## Source counts and caveats

- **HaGRID**: 11,000 of the 31,833 sample images are used (10,000 train + 1,000
  val). `prepare` copies the selected frames into `data/train/hagrid/images/`
  and adds them to the manifests; the raw download under `data/raw/` is only
  needed when re-running `prepare`.
- **IPN Hand positives**: 1,018 frames total. All are used, but the train
  manifest contains 4,550 samples from only 910 unique frames, so each train
  frame is repeated five times. This is a 5x oversampling of IPN in the current
  training set. Confirm it is intentional; deduplicating would reduce the
  training set to about 14,432 unique source images.
- **IPN Hand negatives**: 594 frames total, all used (539 train + 55 val).
- **COCO**: 324 images total, all used (292 train + 32 val).
- **LFW**: 1,000 images total, all used (900 train + 100 val).
- **AMI close-up**: 2,000 frames total, all used (1,791 train + 209 val).
- **Manifest validity**: all `file` paths in both manifests currently resolve to
  existing files.

## Evaluation and generated data

| Path | Purpose | Used for training? |
|---|---|---|
| `data/eval/user_recordings/20261129-130133/` | Default demo/evaluation recording with `manual_labels.json` | No |
| `data/eval/user_recordings/empty_holdout/` | Empty-scene frames for false-positive checks (`evaluate_yolo.py --empty-only`) | No |
| `previews/` | Generated tap/hold demo video and screenshots | No |

`20261129-130133` is the default input of `DevTools/demo.py` and
`DevTools/evaluate_yolo.py`. `empty_holdout` is an optional evaluation set, not
part of the default training pipeline.

The `20261129-130133` directory also contains manually generated inspection
images/videos (`boxcheck*`, `labelcheck*`, `label_overlay.mp4`, etc.) and capture
metadata (`frames.jsonl`, `meta.json`). They are not read by the annotation/demo/
evaluation code; only `frames/`, `labels.json`, and `manual_labels.json` take part
in that flow.

## Removed: previously present but unused

These paths were present but not consumed by the current build or training code.
They were moved out of the active dataset tree to
`DevTools/.local/removed-dataset-parts-20261205/` (git-ignored):

| Path | Files | Reason |
|---|---:|---|
| `data/train/negatives/livestream/face_crops/` | 2,000 | Never read by `build` or training; `face_crop` fields were removed from the manifests |
| `data/train/negatives/livestream/hard_crops/` | 1,859 | No manifest field or code reference |
| `data/eval/user_recordings/20261129-230407/` | 327 | Not referenced by any current script |

`previews/` is generated output, not a dataset; it is ignored by git and can be
deleted at any time.

## Manifests

`data/train/manifests/train.jsonl` and `val.jsonl` are the single training
index for all sources, including HaGRID. Each line is one sample:

```json
{"file": "ipn/images/00441.jpg",
 "hands": [{"bbox": [0.34, 0.83, 0.56, 0.99], "side": "left"}],
 "source": "ipn",
 "video": "1CM42_9_R_#168"}
```

- `file`: image path, relative to `data/train/`. HaGRID rows use
  `hagrid/images/hg_<uuid>.jpg`.
- `hands`: normalized `[x1, y1, x2, y2]` boxes and `left` / `right` side. An
  empty list marks a negative/background sample.
- `source`: `hagrid`, `ipn`, `ipn_negative`, `negative`, or `livestream`.
- `video`: optional source video metadata for livestream samples.

`source: "negative"` covers both COCO and LFW; the file name prefix
(`coco_*` or `lfw_*`) identifies the original source. `source: "hagrid"` rows
are rewritten by `prepare`; do not edit them by hand.

## Commands

`online_datasets.py` is split into `download`, `prepare`, `build`, and `preview`
layers.

```bash
# List known raw sources, licenses, and download sizes.
python -m dl_model.datasets.online_datasets download --list

# Optional: download the HaGRID 30k sample (~1.0 GB).
python -m dl_model.datasets.online_datasets download hagrid-sample --yes

# Materialize the selected HaGRID frames into data/train/hagrid + manifests.
python -m dl_model.datasets.online_datasets prepare hagrid-sample \
  --hagrid data/raw/hagrid-sample/hagrid-sample-30k-384p --force

# IPN Hand: downloader + offsets + 21-point landmark export + materialize.
python -m dl_model.datasets.online_datasets prepare ipn --download --force

# AMI close-up hard negatives.
python -m dl_model.datasets.online_datasets prepare ami --force

# LFW / COCO public negatives.
python -m dl_model.datasets.online_datasets prepare negatives --force

# Or run every prepare source in order.
python -m dl_model.datasets.online_datasets prepare all --force

# Build the YOLO dataset from manifests. Add --force to replace an existing output.
python -m dl_model.datasets.online_datasets build --force

# Export labelled preview images for the README/report.
python -m dl_model.datasets.online_datasets preview --count 8
```

`download` only fetches and extracts raw archives; `prepare` materializes a raw
source into `data/train/<source>/` and rewrites its manifest rows; `build` reads
manifests only and never downloads. Datasets that need registration or a manual
click-through (`ipn`, `coco`, `lfw`, `ami`) print their official page and license
instead of guessing a URL. After downloading one manually, pass it with
`--url <archive-or-url>`.

Raw HaGRID archives are optional download-only inputs under `data/raw/`; the
other sources are already materialized under `data/train/`. The materialized
frames and `yolo_hand/` are what training and evaluation use.
