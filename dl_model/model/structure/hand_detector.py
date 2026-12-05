"""Single-class hand detector structure (YOLOv8n).

Sibling of ``classifier.py``: the model wrapper lives in ``model/structure``
and loads a checkpoint from ``dl_model/checkpoints``. The original classifier
still serves the digit demo; this detector is the hand-gesture backend, so the
package layout, training entry and checkpoint convention are unchanged.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import torch
from PIL import Image
from torch import nn

DEFAULT_WEIGHTS = Path(__file__).resolve().parents[2] / "checkpoints" / "yolo_hand.pt"


def _to_numpy(value: torch.Tensor | np.ndarray) -> np.ndarray:
    """Ultralytics may hand back a tensor or an array depending on the backend."""
    if isinstance(value, torch.Tensor):
        return value.detach().cpu().numpy()
    return np.asarray(value)


@dataclass
class RawHand:
    side: str
    box: tuple[float, float, float, float]
    score: float
    probability: float


class HandDetector(nn.Module):
    """Detect at most one hand per image half. Call it like the original model."""

    def __init__(
        self,
        weights: Path | str = DEFAULT_WEIGHTS,
        imgsz: int = 640,
        confidence: float = 0.05,
        iou: float = 0.5,
        device: str | None = None,
    ):
        super().__init__()
        from ultralytics import YOLO

        self.weights = Path(weights)
        self.model = YOLO(str(self.weights))
        self.imgsz = imgsz
        self.confidence = confidence
        self.iou = iou
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.model.to(self.device)

    def forward(self, image: Image.Image | np.ndarray) -> list[RawHand]:
        if isinstance(image, np.ndarray):
            image = Image.fromarray(image).convert("RGB")
        image = image.convert("RGB")
        width, height = image.size
        # Follow the module's actual device so .to() / .cpu() stay authoritative.
        device = str(next(self.parameters()).device)
        result = self.model.predict(
            source=image,
            imgsz=self.imgsz,
            conf=self.confidence,
            iou=self.iou,
            device=device,
            verbose=False,
        )[0]
        boxes = result.boxes
        if boxes is None or len(boxes) == 0:
            return []

        xyxy = _to_numpy(boxes.xyxy)
        scores = _to_numpy(boxes.conf)
        best: dict[str, RawHand] = {}
        for (x1, y1, x2, y2), score in zip(xyxy, scores):
            box = (
                max(0.0, float(x1) / width), max(0.0, float(y1) / height),
                min(1.0, float(x2) / width), min(1.0, float(y2) / height),
            )
            side = "left" if (box[0] + box[2]) / 2 < 0.5 else "right"
            hand = RawHand(side, box, float(score), float(score))
            if side not in best or hand.score > best[side].score:
                best[side] = hand
        return list(best.values())

    def detect(self, image: Image.Image | np.ndarray) -> list[RawHand]:
        return self.forward(image)

    def warmup(self) -> None:
        """Run one throw-away inference so CUDA kernels are compiled up front."""
        width = self.imgsz
        height = max(1, round(width * 9 / 16))
        self.detect(Image.new("RGB", (width, height), (0, 0, 0)))

    def reset(self) -> None:
        return None
