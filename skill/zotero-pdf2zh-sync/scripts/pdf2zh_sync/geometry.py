from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Iterable


class TransformError(ValueError):
    pass


@dataclass(frozen=True)
class Box:
    x0: float
    y0: float
    x1: float
    y1: float

    def __post_init__(self) -> None:
        if not all(isfinite(value) for value in (self.x0, self.y0, self.x1, self.y1)):
            raise TransformError("box contains a non-finite coordinate")
        if self.x1 <= self.x0 or self.y1 <= self.y0:
            raise TransformError("box must have positive width and height")

    @property
    def width(self) -> float:
        return self.x1 - self.x0

    @property
    def height(self) -> float:
        return self.y1 - self.y0

    def contains(self, x: float, y: float, *, tolerance: float = 0.01) -> bool:
        return (
            self.x0 - tolerance <= x <= self.x1 + tolerance
            and self.y0 - tolerance <= y <= self.y1 + tolerance
        )


def _normalize_rotation(rotation: int) -> int:
    value = int(rotation) % 360
    if value not in {0, 90, 180, 270}:
        raise TransformError(f"unsupported page rotation: {rotation}")
    return value


def _to_display(u: float, v: float, rotation: int) -> tuple[float, float]:
    if rotation == 0:
        return u, v
    if rotation == 90:
        return v, 1.0 - u
    if rotation == 180:
        return 1.0 - u, 1.0 - v
    return 1.0 - v, u


def _from_display(u: float, v: float, rotation: int) -> tuple[float, float]:
    if rotation == 0:
        return u, v
    if rotation == 90:
        return 1.0 - v, u
    if rotation == 180:
        return 1.0 - u, 1.0 - v
    return v, 1.0 - u


@dataclass(frozen=True)
class PageTransform:
    source_box: Box
    target_box: Box
    source_rotation: int = 0
    target_rotation: int = 0

    @classmethod
    def from_boxes(
        cls,
        source_box: Box,
        target_box: Box,
        *,
        source_rotation: int = 0,
        target_rotation: int = 0,
    ) -> "PageTransform":
        return cls(
            source_box=source_box,
            target_box=target_box,
            source_rotation=_normalize_rotation(source_rotation),
            target_rotation=_normalize_rotation(target_rotation),
        )

    def map_point(self, point: tuple[float, float]) -> tuple[float, float]:
        x, y = (float(point[0]), float(point[1]))
        if not self.source_box.contains(x, y):
            raise TransformError(f"source point ({x}, {y}) is outside the source page box")
        u = (x - self.source_box.x0) / self.source_box.width
        v = (y - self.source_box.y0) / self.source_box.height
        display_u, display_v = _to_display(u, v, self.source_rotation)
        target_u, target_v = _from_display(display_u, display_v, self.target_rotation)
        mapped = (
            self.target_box.x0 + target_u * self.target_box.width,
            self.target_box.y0 + target_v * self.target_box.height,
        )
        if not self.target_box.contains(*mapped):
            raise TransformError("mapped point is outside the target page box")
        return mapped

    def map_rect(self, rect: Iterable[float]) -> tuple[float, float, float, float]:
        values = tuple(float(value) for value in rect)
        if len(values) != 4:
            raise TransformError("rectangle must contain four coordinates")
        x0, y0, x1, y1 = values
        if x1 < x0 or y1 < y0:
            raise TransformError("rectangle coordinates are not normalized")
        points = (
            self.map_point((x0, y0)),
            self.map_point((x0, y1)),
            self.map_point((x1, y0)),
            self.map_point((x1, y1)),
        )
        xs = [point[0] for point in points]
        ys = [point[1] for point in points]
        mapped = (min(xs), min(ys), max(xs), max(ys))
        if not self.target_box.contains(mapped[0], mapped[1]) or not self.target_box.contains(mapped[2], mapped[3]):
            raise TransformError("mapped rectangle is outside the target page box")
        return mapped

    def map_path(self, path: Iterable[float]) -> tuple[float, ...]:
        values = tuple(float(value) for value in path)
        if len(values) < 2 or len(values) % 2:
            raise TransformError("ink path must contain x/y coordinate pairs")
        mapped: list[float] = []
        for offset in range(0, len(values), 2):
            mapped.extend(self.map_point((values[offset], values[offset + 1])))
        return tuple(mapped)
