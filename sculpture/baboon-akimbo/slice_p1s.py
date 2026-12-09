"""Slice the statue STL for the P1S with tree supports, using the Bambu Studio CLI.

  python3 slice_p1s.py baboon-emperor-v2-200mm.stl sliced/

Profiles: P1S 0.4 nozzle, 0.16mm Optimal, Bambu PLA Basic, flattened from Bambu Studio's own BBL set
(same approach as catalog/scripts/slice-models.mjs). Writes OUT/<name>.gcode.3mf ready for the printer.
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

APP = Path("/Applications/BambuStudio.app")
BIN = APP / "Contents/MacOS/BambuStudio"
PROFILES = APP / "Contents/Resources/profiles/BBL"
PICK = {"machine": "Bambu Lab P1S 0.4 nozzle", "process": "0.16mm Optimal @BBL X1C", "filament": "Bambu PLA Basic @BBL X1C"}
PROCESS_OVERRIDES = {
    "enable_support": "1",
    "support_type": "tree(auto)",
    "support_threshold_angle": "30",
    "support_on_build_plate_only": "0",
    "brim_type": "auto_brim",
    "wall_loops": "3",
    "sparse_infill_density": "12%",
}


def flat(kind, name):
    own = json.loads((PROFILES / kind / f"{name}.json").read_text())
    base = flat(kind, own["inherits"]) if own.get("inherits") else {}
    own.pop("inherits", None)
    return {**base, **own}


def main():
    stl, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    out.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="slice-"))
    files = {}
    for kind, name in PICK.items():
        p = flat(kind, name)
        if kind == "process":
            p.update(PROCESS_OVERRIDES)
        files[kind] = tmp / f"{kind}.json"
        files[kind].write_text(json.dumps(p))
    name = stl.stem + ".gcode.3mf"
    cmd = [str(BIN), "--orient", "0", "--arrange", "1", "--slice", "0", "--outputdir", str(out), "--export-3mf", name,
           "--load-settings", f"{files['machine']};{files['process']}", "--load-filaments", str(files["filament"]), str(stl)]
    r = subprocess.run(cmd, cwd=tmp, capture_output=True, text=True)
    res = out / "result.json"
    print("exit", r.returncode, res.read_text()[:400] if res.exists() else "")
    print("WROTE" if (out / name).exists() else "MISSING", out / name)


if __name__ == "__main__":
    main()
