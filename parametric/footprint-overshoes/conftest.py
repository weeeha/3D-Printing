"""Put cad-skill and this folder on sys.path (CAD_SKILL overrides the cad-skill location)."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from overshoe._paths import add_cad_skill  # noqa: E402

add_cad_skill()


def pytest_configure(config):
    config.addinivalue_line("markers", "slow: pitch-1 builds (still part of the full suite)")
