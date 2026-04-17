from __future__ import annotations

from collections import Counter


class RunMetrics:
    def __init__(self) -> None:
        self._counter: Counter[str] = Counter()

    def inc(self, key: str, amount: int = 1) -> None:
        self._counter[key] += amount

    def as_dict(self) -> dict[str, int]:
        return dict(self._counter)
