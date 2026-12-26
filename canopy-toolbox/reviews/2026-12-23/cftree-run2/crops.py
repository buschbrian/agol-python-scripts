"""Re-create October's segment for each reviewed tree on a local tile, from a 60 m neighbourhood.

CFTree works down from the highest return in 1.5 m layers, so a lone marker at the full tile's top keeps the layers aligned.
"""
from concurrent.futures import ProcessPoolExecutor
import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from common import CFTREE, HALO, RUNS, core, neighbors, source
from segment import stage

R = 60.0
OUT = RUNS/"answered"


def window(tile, b):
    parts = []
    for n in neighbors(tile):
        if source(n):
            p = stage(n)
            parts.append(np.asarray(p[(p[:, 0] >= b[0]) & (p[:, 0] < b[2]) & (p[:, 1] >= b[1]) & (p[:, 1] < b[3])]))
    return np.concatenate(parts)


def crop(job):
    r, zmax = job
    p = window(r["tile"], (r["x"]-R, r["y"]-R, r["x"]+R, r["y"]+R))
    marker = np.array([[r["x"]-R-50, r["y"]-R-50, zmax]])
    with tempfile.TemporaryDirectory() as d:
        a, b = Path(d)/"in.xyz", Path(d)/"out.xyz"
        np.savetxt(a, np.vstack((marker, p[:, :3])), fmt="%.6f")
        subprocess.run([str(CFTREE/"separate"), str(a), str(b), "2.5", "1.5", "3"], stdout=subprocess.DEVNULL, check=True)
        s = np.loadtxt(b, ndmin=2)
    hit = np.flatnonzero(np.abs(s[:, 1:]-[r["x"], r["y"], r["z"]]).max(axis=1) < 0.002)
    if not len(hit):
        return dict(r, state="not segmented")
    t = s[s[:, 0] == s[hit[0], 0], 1:]
    top = t[np.lexsort((t[:, 0], t[:, 1], -t[:, 2]))[0]]
    if np.abs(top-[r["x"], r["y"], r["z"]]).max() > 0.002:
        return dict(r, state="chance id match")
    if np.abs(t[:, :2]-[r["x"], r["y"]]).max() > R-2 or len(t) < 50:
        return dict(r, state="too large or small for the crop", points=len(t))
    np.save(OUT/f"{r['id']}.npy", t)
    return dict(r, state="ok", points=len(t), width_m=round(float(np.ptp(t[:, :2], axis=0).max()), 1))


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    rec = json.loads((RUNS/"answered.json").read_text())
    tops = {}
    for tile in {r["tile"] for r in rec["hits"]}:
        x0, y0, x1, y1 = core(tile)
        tops[tile] = max(float(w[:, 2].max()) for w in [window(tile, (x0-HALO, y0-HALO, x1+HALO, y1+HALO))])
    with ProcessPoolExecutor(8) as pool:
        out = list(pool.map(crop, [(r, tops[r["tile"]]) for r in rec["hits"]]))
    (RUNS/"answered-segments.json").write_text(json.dumps(out, indent=1))
    from collections import Counter
    print(Counter(r["state"] for r in out))
    print(Counter(r["answer"] for r in out if r["state"] == "ok"))
