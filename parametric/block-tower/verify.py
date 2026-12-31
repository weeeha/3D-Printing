"""Check the built parts: watertight, each block resting on something, and its
centre sitting over the span of the blocks that hold it up."""
import glob, json, sys
import trimesh

d = sys.argv[1] if len(sys.argv) > 1 else "stl"
m = json.load(open(f"{d}/parts.json"))
bad = [f for f in sorted(glob.glob(f"{d}/[0-9]*.stl")) if not trimesh.load(f).is_watertight]
ok = not bad
for p in m:
    if p["z"] < 0.01:
        continue
    sup = [q for q in m if abs(q["z"] + q["h"] - p["z"]) < 0.05 and
           min(p["x"] + p["w"] / 2, q["x"] + q["w"] / 2) - max(p["x"] - p["w"] / 2, q["x"] - q["w"] / 2) > 0.2]
    if not sup:
        print("FLOATING", p["name"]); ok = False; continue
    lo = min(max(q["x"] - q["w"] / 2, p["x"] - p["w"] / 2) for q in sup)
    hi = max(min(q["x"] + q["w"] / 2, p["x"] + p["w"] / 2) for q in sup)
    if not lo <= p["x"] <= hi:
        print("TIPS", p["name"], "on", [q["name"] for q in sup]); ok = False
print(f"{len(m)} parts, non-watertight: {bad or 'none'}, {'OK' if ok else 'PROBLEMS'}")
print("overall height %.1f mm" % max(p["z"] + p["h"] for p in m))
