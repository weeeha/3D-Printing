"""Put cad-skill (outline_from_scan, preview, ...) on sys.path. CAD_SKILL overrides its location."""
import os
import sys
from pathlib import Path

CAD_SKILL = Path(os.environ.get("CAD_SKILL", Path.home() / "ClaudeCode Projects" / "cad-skill"))


def add_cad_skill() -> None:
    if str(CAD_SKILL) not in sys.path:
        sys.path.insert(0, str(CAD_SKILL))
