"""Second round: put each reviewed tree through the whole method (mask, CFTree) in a 60 m neighbourhood.

    crops2.py seen|fresh      seen: the 17 round-one tiles; fresh: every other survey tile
    crops2.py combined        third round: both sets again, with everything inside a building outline removed
"""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

from common import CFTREE, HALO, RUNS, core, neighbors, source
from crops import R, window
from find_answers import scan, wanted
from segment import above_or_outside, outside, roof, stage

HOLDOUT = ("12TVL3302", "12TVL2203")


def separate(p, marker):
    with tempfile.TemporaryDirectory() as d:
        a, b = Path(d)/"in.xyz", Path(d)/"out.xyz"
        np.savetxt(a, np.vstack((marker, p[:, :3])), fmt="%.6f")
        subprocess.run([str(CFTREE/"separate"), str(a), str(b), "2.5", "1.5", "3"], stdout=subprocess.DEVNULL, check=True)
        return np.loadtxt(b, ndmin=2)


def key(p):
    return [tuple(r) for r in np.rint(p*1000).astype(np.int64).tolist()]


def crop(job):
    r, zmax, out, keep_returns = job
    b = r["x"]-R, r["y"]-R, r["x"]+R, r["y"]+R
    p = window(r["tile"], b)
    at, marker = np.array([r["x"], r["y"], r["z"]]), np.array([[b[0]-50, b[1]-50, zmax]])
    s = separate(p, marker)
    hit = np.flatnonzero(np.abs(s[:, 1:]-at).max(axis=1) < 0.002)
    if not len(hit):
        return dict(r, state="not segmented")
    t = s[s[:, 0] == s[hit[0], 0], 1:]
    if np.abs(t[np.lexsort((t[:, 0], t[:, 1], -t[:, 2]))[0]]-at).max() > 0.002:
        return dict(r, state="chance id match")
    if np.abs(t[:, :2]-at[:2]).max() > R-2 or len(t) < 50:
        return dict(r, state="too large or small for the crop", points=len(t))
    m = separate(p[keep_returns(p, b)], marker)
    mine = set(key(t))
    own = np.array([k in mine for k in key(m[:, 1:])])
    keep = np.isin(m[:, 0], np.unique(m[own, 0]))
    from scipy.spatial import ConvexHull
    width = 2*np.sqrt(ConvexHull(t[:, :2]).volume/np.pi)
    np.savez(out/f"{r['id']}.npz", rows=m[keep], own=own[keep], original=len(t))
    return dict(r, state="ok", points=len(t), kept=int(own.sum()), width_m=round(float(width), 1))


def halo_top(tile):
    x0, y0, x1, y1 = core(tile)
    return float(window(tile, (x0-HALO, y0-HALO, x1+HALO, y1+HALO))[:, 2].max())


def prepare(tile):
    stage(tile)
    roof(tile)


def combined():
    for which in ("seen", "fresh"):
        rec = [r for r in json.loads((RUNS/f"answers-{which}.json").read_text()) if r["state"] == "ok"]
        out = RUNS/f"answers-{which}-combined"
        out.mkdir(exist_ok=True)
        used = sorted({r["tile"] for r in rec})
        with ProcessPoolExecutor(8) as pool:
            top = dict(zip(used, pool.map(halo_top, used)))
            new = list(pool.map(crop, [(r, top[r["tile"]], out, outside) for r in rec]))
        (RUNS/f"answers-{which}-combined.json").write_text(json.dumps(new, indent=1))
        print(which, Counter(r["state"] for r in new))


if __name__ == "__main__":
    which = sys.argv[1]
    if which == "combined":
        combined()
        sys.exit()
    seen = {f.name[:9] for f in (RUNS/"round1-tiles").iterdir()}
    survey = (RUNS/"survey.txt").read_text().split()
    tiles = [t for t in survey if source(t) and t not in HOLDOUT and (t in seen) == (which == "seen")]
    out = RUNS/f"answers-{which}"
    out.mkdir(exist_ok=True)
    around = sorted({n for t in tiles for n in neighbors(t) if n in survey and source(n)})
    with ProcessPoolExecutor(7) as pool:
        list(pool.map(prepare, around))
        found = [r for h, _, _ in pool.map(scan, tiles) for r in h]
        used = sorted({r["tile"] for r in found})
        top = dict(zip(used, pool.map(halo_top, used)))
        rec = list(pool.map(crop, [(r, top[r["tile"]], out, above_or_outside) for r in found]))
    ans = wanted()
    rec = [dict(r, answer=ans[r["id"]]) for r in rec]
    (RUNS/f"answers-{which}.json").write_text(json.dumps(rec, indent=1))
    print(len(tiles), "tiles", Counter(r["state"] for r in rec), Counter(r["answer"] for r in rec if r["state"] == "ok"))
