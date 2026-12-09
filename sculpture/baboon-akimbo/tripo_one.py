"""One image to a textured mesh with Tripo h3.1 on fal ($0.60: HD texture + detailed geometry).

  FAL_KEY=... python3 tripo_one.py IMAGE.png OUT.glb

FAL_KEY comes only from the environment and is never printed. The result JSON is saved next to the GLB.
"""
import base64
import io
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

from PIL import Image

ENDPOINT = "tripo3d/h3.1/image-to-3d"
ARGS = {"pbr": True, "texture": True, "texture_quality": "detailed", "geometry_quality": "detailed",
        "face_limit": 300000, "texture_alignment": "original_image", "enable_safety_checker": True}


def call(method, url, key, body=None):
    req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": "Key " + key, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read())


def data_uri(path):
    buf = io.BytesIO()
    Image.open(path).convert("RGB").save(buf, "JPEG", quality=92)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def main():
    # One image: tripo_one.py IMG OUT.glb. Four views (front, left, back, right): tripo_one.py --mv F L B R OUT.glb
    global ENDPOINT
    if sys.argv[1] == "--mv":
        ENDPOINT = "tripo3d/h3.1/multiview-to-3d"
        imgs, out = [Path(p) for p in sys.argv[2:6]], Path(sys.argv[6])
        body = dict(ARGS, image_urls=[data_uri(p) for p in imgs])
    else:
        out = Path(sys.argv[2])
        body = dict(ARGS, image_url=data_uri(Path(sys.argv[1])))
    key = os.environ.get("FAL_KEY") or sys.exit("no FAL_KEY in the environment")
    t0 = time.time()
    sub = call("POST", f"https://queue.fal.run/{ENDPOINT}", key, body)
    print("submitted", sub["request_id"], flush=True)
    while call("GET", sub["status_url"], key).get("status") != "COMPLETED":
        if time.time() - t0 > 1200:
            sys.exit("timed out after 20 min")
        time.sleep(10)
    res = call("GET", sub["response_url"], key)
    mu = res.get("model_urls") or {}
    url = next((mu[k]["url"] for k in ("pbr_model", "base_model", "glb") if isinstance(mu.get(k), dict) and mu[k].get("url")),
               (res.get("model_mesh") or {}).get("url"))
    out.parent.mkdir(parents=True, exist_ok=True)
    urllib.request.urlretrieve(url, out)
    out.with_suffix(".json").write_text(json.dumps({"endpoint": ENDPOINT, "request_id": sub["request_id"], "price": 0.60,
                                                    "seconds": round(time.time() - t0), "args": ARGS,
                                                    "result_keys": list(res.keys())}, indent=2))
    print(f"WROTE {out} in {round(time.time() - t0)} s, {out.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
