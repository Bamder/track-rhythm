"""Training entry point for the hand detector.

Same shape as the original trainer: a ``Trainer`` with ``train`` / ``test`` /
``save`` / ``load_checkpoint``, one argparse entry and one ``run_with_argument``.
The model body is YOLOv8n instead of the digit classifier.
"""

import argparse
import shutil

from pathlib import Path

import torch

from dl_model.datasets.online_datasets import DATA_YAML
from dl_model.model.scripts import data_loader

ROOT = Path(__file__).resolve().parents[2]
CHECKPOINT = ROOT / "checkpoints" / "yolo_hand.pt"
DEFAULT_WEIGHTS = "yolov8n.pt"


class Trainer:

    def __init__(
        self,
        weights: str | Path = DEFAULT_WEIGHTS,
        device: str | torch.device | None = None,
    ):
        self.weights = weights
        self.device = self._resolve_device(device)
        self.model = None
        self.best: Path | None = None

    def _resolve_device(self, device: str | torch.device | None = None) -> str:
        if device is None:
            return "0" if torch.cuda.is_available() else "cpu"
        return str(device)

    def _torch_device(self) -> str:
        # Ultralytics accepts "0" for train/val, but Model.to() needs "cuda:0".
        if self.device.isdigit():
            return f"cuda:{self.device}"
        return self.device

    def set_device(self, device: str | torch.device | None = None) -> None:
        self.device = self._resolve_device(device)

    def load_checkpoint(self, checkpoint_path: Path):
        from ultralytics import YOLO

        self.model = YOLO(str(checkpoint_path))
        self.model.to(self._torch_device())
        self.best = Path(checkpoint_path)
        return self.model

    def train(
        self,
        data: Path,
        epochs: int = 30,
        imgsz: int = 640,
        batch: int = 16,
        workers: int = 8,
        name: str = "hand_yolov8n_640",
    ) -> dict:
        from ultralytics import YOLO

        project = Path(data).parent / "runs"
        self.model = YOLO(str(self.weights))
        self.model.train(
            data=str(data),
            epochs=epochs,
            imgsz=imgsz,
            batch=batch,
            workers=workers,
            device=self.device,
            project=str(project),
            name=name,
            exist_ok=True,
            patience=10,
            seed=0,
            amp=True,
            plots=True,
        )
        self.best = project / name / "weights" / "best.pt"
        return {"best": str(self.best)}

    def save(self, path: Path) -> None:
        if self.best is None or not self.best.is_file():
            raise RuntimeError("no trained checkpoint; run train() first.")
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(self.best, path)

    def test(
        self,
        data: Path,
        split: str = "val",
        imgsz: int = 640,
    ) -> dict:
        if self.model is None:
            raise RuntimeError("no model loaded; call load_checkpoint() or train() first.")

        metrics = self.model.val(
            data=str(data),
            split=split,
            imgsz=imgsz,
            device=self.device,
            project=str(Path(data).parent / "runs"),
            name="val",
            exist_ok=True,
            verbose=False,
        )
        box = metrics.box
        result = {
            "precision": float(box.mp),
            "recall": float(box.mr),
            "map50": float(box.map50),
            "map": float(box.map),
            "samples": len(data_loader.load_dataset(data)[split]),
        }
        print(
            f"* val precision {result['precision']:.3f} | "
            f"recall {result['recall']:.3f} | "
            f"mAP50 {result['map50']:.3f} | mAP {result['map']:.3f}"
        )
        return result

    def resume(
        self,
        checkpoint_path: Path,
        data: Path,
        epochs: int = 30,
        imgsz: int = 640,
        batch: int = 16,
        workers: int = 8,
    ) -> dict:
        self.load_checkpoint(checkpoint_path)
        self.weights = checkpoint_path
        return self.train(data, epochs=epochs, imgsz=imgsz, batch=batch, workers=workers)


def build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dl_model.model.scripts.train",
        description="Trainer for the YOLO hand detector: test-only or full train-test run.",
    )

    parser.add_argument(
        "--mode",
        choices=("testonly", "full"),
        default="full",
        help="testonly: only load checkpoint and run val; full: run train before val (default).",
    )
    parser.add_argument("--data", type=Path, default=DATA_YAML)
    parser.add_argument("--weights", default=DEFAULT_WEIGHTS)
    parser.add_argument("--epochs", type=int, default=30)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--batch", type=int, default=16)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--device", default=None)
    parser.add_argument("--name", default="hand_yolov8n_640")

    return parser


def run_with_argument(args: argparse.Namespace) -> dict:
    dataset = data_loader.load_dataset(args.data)
    print(f"* train {len(dataset['train'])} | val {len(dataset['val'])} | classes {dataset['names']}")

    trainer = Trainer(args.weights, args.device)

    if args.mode == "full":
        trainer.train(
            data=args.data,
            epochs=args.epochs,
            imgsz=args.imgsz,
            batch=args.batch,
            workers=args.workers,
            name=args.name,
        )
        trainer.save(CHECKPOINT)
        print(f"* checkpoint saved to {CHECKPOINT}")
        trainer = Trainer(CHECKPOINT, args.device)

    trainer.load_checkpoint(CHECKPOINT)
    return trainer.test(args.data, split="val", imgsz=args.imgsz)


if __name__ == "__main__":
    run_with_argument(build_argument_parser().parse_args())
