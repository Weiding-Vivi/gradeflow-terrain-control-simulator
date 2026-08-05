"""One-dimensional terrain profile utilities for simulated telemetry."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Iterable, List, Optional


@dataclass(frozen=True)
class TerrainPoint:
    position: float
    elevation: float


class TerrainProfile:
    """Stores ordered terrain points for telemetry generation."""

    def __init__(self, points: Iterable[TerrainPoint]) -> None:
        self._points: List[TerrainPoint] = list(points)
        if len(self._points) < 2:
            raise ValueError("terrain profile requires at least two points")

        previous_position: Optional[float] = None
        for point in self._points:
            if not math.isfinite(point.position) or not math.isfinite(point.elevation):
                raise ValueError("terrain profile points must be finite")
            if previous_position is not None and point.position <= previous_position:
                raise ValueError("terrain positions must be strictly increasing")
            previous_position = point.position

    @property
    def points(self) -> List[TerrainPoint]:
        return list(self._points)

    @property
    def min_position(self) -> float:
        return self._points[0].position

    @property
    def max_position(self) -> float:
        return self._points[-1].position

    def contains(self, position: float) -> bool:
        return (
            math.isfinite(position)
            and self.min_position <= position <= self.max_position
        )

    def elevation_at(self, position: float) -> Optional[float]:
        if not self.contains(position):
            return None

        for point in self._points:
            if point.position == position:
                return point.elevation

        upper_index = 1
        while self._points[upper_index].position < position:
            upper_index += 1

        lower = self._points[upper_index - 1]
        upper = self._points[upper_index]
        span = upper.position - lower.position
        fraction = (position - lower.position) / span
        return lower.elevation + fraction * (upper.elevation - lower.elevation)
