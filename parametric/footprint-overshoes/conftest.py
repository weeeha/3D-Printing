"""Put cad-skill and this folder on sys.path (CAD_SKILL overrides the cad-skill location)."""
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CAD_SKILL = Path(os.environ.get("CAD_SKILL", Path.home() / "ClaudeCode Projects" / "cad-skill"))
for p in (CAD_SKILL, HERE):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
