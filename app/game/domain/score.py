from __future__ import annotations

from dataclasses import dataclass, field

BASE_SCORE = {"EP": 100, "Perfect": 80, "Great": 50, "Miss": 0}
ACCURACY_VALUE = {"EP": 1.0, "Perfect": 0.8, "Great": 0.5, "Miss": 0.0}


@dataclass
class Score:
    score: int = 0
    combo: int = 0
    max_combo: int = 0
    accuracy_sum: float = 0.0
    accuracy_count: int = 0
    counts: dict[str, int] = field(
        default_factory=lambda: {
            "EP": 0,
            "Perfect": 0,
            "Great": 0,
            "Miss": 0,
            "Complete": 0,
            "Broken": 0,
        }
    )

    @property
    def accuracy(self) -> float:
        if self.accuracy_count == 0:
            return 100.0
        return self.accuracy_sum / self.accuracy_count * 100.0

    def on_judge(self, kind: str, grade: str) -> None:
        if kind in {"tap", "head", "miss"}:
            self.score += BASE_SCORE.get(grade, 0)
            self.accuracy_sum += ACCURACY_VALUE.get(grade, 0.0)
            self.accuracy_count += 1
            self.counts[grade] = self.counts.get(grade, 0) + 1
            self._apply_combo(grade != "Miss")
            return

        if kind == "tail":
            if grade == "Complete":
                self.score += 50
                self.accuracy_sum += 1.0
                self.accuracy_count += 1
                self.counts["Complete"] += 1
                self._apply_combo(True)
            else:
                self.accuracy_count += 1
                self.counts["Broken"] += 1
                self._apply_combo(False)

    def _apply_combo(self, success: bool) -> None:
        if success:
            self.combo += 1
            self.max_combo = max(self.max_combo, self.combo)
        else:
            self.combo = 0

    def to_dict(self) -> dict:
        return {
            "score": self.score,
            "combo": self.combo,
            "maxCombo": self.max_combo,
            "accuracy": round(self.accuracy, 3),
            "counts": dict(self.counts),
        }
