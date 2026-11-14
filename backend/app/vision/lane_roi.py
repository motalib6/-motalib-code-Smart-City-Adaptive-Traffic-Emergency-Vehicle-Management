"""Lane ROI polygons — N/S/E/W regions of a camera frame (fractions 0..1).

Coordinates are configurable per camera; defaults assume a standard
four-way junction view. Detection centres falling inside a polygon count
toward that approach.
"""
from __future__ import annotations

DEFAULT_ROIS: dict[str, list[tuple[float, float]]] = {
    # North inbound approach (top center/left)
    "N": [(0.20, 0.0), (0.75, 0.0), (0.75, 0.48), (0.20, 0.48)],
    # South outbound/inbound approach (bottom center)
    "S": [(0.20, 0.52), (0.75, 0.52), (0.75, 1.0), (0.20, 1.0)],
    # East approach
    "E": [(0.55, 0.30), (1.0, 0.30), (1.0, 0.70), (0.55, 0.70)],
    # West approach
    "W": [(0.0, 0.30), (0.45, 0.30), (0.45, 0.70), (0.0, 0.70)],
}


def point_in_polygon(x: float, y: float, polygon: list[tuple[float, float]]) -> bool:
    inside = False
    n = len(polygon)
    for i in range(n):
        x1, y1 = polygon[i]
        x2, y2 = polygon[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            xinters = (x2 - x1) * (y - y1) / (y2 - y1 + 1e-9) + x1
            if x < xinters:
                inside = not inside
    return inside


def approach_for_point(x: float, y: float, rois: dict | None = None) -> str | None:
    rois = rois or DEFAULT_ROIS
    for approach, poly in rois.items():
        if point_in_polygon(x, y, poly):
            return approach
    return None
