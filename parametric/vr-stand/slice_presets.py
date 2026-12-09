"""Flatten Bambu's system presets for the P1S CLI slice of the cradle (writes machine/process/filament.json).

Then: BambuStudio --slice 1 --arrange 1 --load-settings "machine.json;process.json" \
      --load-filaments filament.json --export-3mf vr_stand_cradle.gcode.3mf vr_stand_cradle.stl
The CLI only accepts these when each keeps its "inherits" system name (else "process not compatible").
Overrides: 3 walls, 15% gyroid, tree supports from the plate only. Result 2026-12-09: 4h57m, 119 g.
"""
import json, sys, pathlib
S = pathlib.Path.home() / "Library/Application Support/BambuStudio/system/BBL"
def load(kind, name):
    d = json.loads((S / kind / f"{name}.json").read_text())
    if "inherits" in d:
        base = load(kind, d.pop("inherits")); base.update(d); d = base
    return d
m = load("machine", "Bambu Lab P1S 0.4 nozzle")
p = load("process", "0.20mm Standard @BBL X1C")
f = load("filament", "Bambu PLA Matte @BBL P1S 0.4 nozzle")
p.update({"wall_loops": "3", "sparse_infill_density": "15%", "sparse_infill_pattern": "gyroid",
          "enable_support": "1", "support_type": "tree(auto)", "support_on_build_plate_only": "1",
          "brim_type": "auto_brim"})
for d, n in ((m, "machine"), (p, "process"), (f, "filament")):
    d["from"] = "User"; d.pop("instantiation", None)
    d["inherits"] = {"machine": "Bambu Lab P1S 0.4 nozzle", "process": "0.20mm Standard @BBL X1C",
                     "filament": "Bambu PLA Matte @BBL P1S 0.4 nozzle"}[n]
    pathlib.Path(f"{n}.json").write_text(json.dumps(d, indent=1))
print("printer_model", m.get("printer_model"), "| compat ok:", "Bambu Lab P1S 0.4 nozzle" in p.get("compatible_printers", []))
