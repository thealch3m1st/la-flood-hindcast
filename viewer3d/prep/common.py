# Shared constants for the 3D viewer data prep. Runs in the post-processing container (or any env with V3D / V3D_OUT).
import os, json, math
E0, N0 = 390000.0, 3755000.0          # world origin (UTM 11N metres); world x = E-E0, world z = -(N-N0), y = elevation
ROOT = os.environ.get("V3D", "/v")      # source/data root (container default /v)
IN = f"{ROOT}/in"
OUT = os.environ.get("V3D_OUT", "/out")  # generated 3D data dir (container default /out)
os.makedirs(OUT, exist_ok=True)
def wj(name, obj):
    with open(f"{OUT}/{name}", "w") as f: json.dump(obj, f, separators=(",", ":"))
def rj(name, default=None):
    p = f"{OUT}/{name}"
    return json.load(open(p)) if os.path.exists(p) else default
