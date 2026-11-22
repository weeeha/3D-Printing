"""Shared test helpers."""
import tempfile
from pathlib import Path

import cadquery as cq
import trimesh


def to_mesh(wp: cq.Workplane, tolerance: float = 0.2) -> trimesh.Trimesh:
    """Export a Workplane to a temporary STL (coarse tessellation) and load it."""
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "part.stl"
        cq.exporters.export(wp, str(path), tolerance=tolerance, angularTolerance=0.3)
        return trimesh.load(str(path), force="mesh")
