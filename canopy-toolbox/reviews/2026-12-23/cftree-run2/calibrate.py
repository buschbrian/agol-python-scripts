"""Choose split settings on the calibration half of the answers; `--score` grades the chosen settings on the other half."""
from concurrent.futures import ProcessPoolExecutor
import itertools
import json
import sys

import numpy as np

from common import RUNS
from split import Params, split

WHOLE = 0.85


def load(held_out):
    rec = [r for r in json.loads((RUNS/"answered-segments.json").read_text())
           if r["state"] == "ok" and r["answer"] in ("MERGED", "ONE_TREE") and r["tile"] != "12TVL3302"]
    return [r for r in rec if (int(r["id"][0], 16) % 2 == 1) == held_out]


def is_split(points, params):
    _, n = np.unique(split(points, params), return_counts=True)
    return n.max()/n.sum() < WHOLE, len(n)


def grade(job):
    params, rec = job
    hit = {"MERGED": [], "ONE_TREE": []}
    for r in rec:
        hit[r["answer"]].append(is_split(np.load(RUNS/"answered"/f"{r['id']}.npy"), params)[0])
    m, o = np.mean(hit["MERGED"]), 1-np.mean(hit["ONE_TREE"])
    return params, len(hit["MERGED"]), len(hit["ONE_TREE"]), float(m), float(o)


if __name__ == "__main__":
    if "--score" in sys.argv:
        s = Params(**json.loads((RUNS/"settings.json").read_text()))
        rec = load(True)
        print(grade((s, rec)))
        for r in rec:
            print(r["id"], r["tile"], r["answer"], r["points"], r["width_m"], is_split(np.load(RUNS/"answered"/f"{r['id']}.npy"), s))
        sys.exit()
    rec = load(False)
    grid = [Params(s, p, d) for s, p, d in itertools.product((0.7, 1.0, 1.5, 2.0), (0.3, 0.5, 0.75, 1.0, 1.5, 2.0), (2.0, 3.0, 4.0))]
    with ProcessPoolExecutor(8) as pool:
        out = list(pool.map(grade, [(g, rec) for g in grid]))
    out.sort(key=lambda t: -(t[3]+t[4]))
    for p, a, b, m, o in out[:25]:
        print(f"sigma {p.sigma} prominence {p.prominence} distance {p.distance}  merged split {m:.2f} of {a}  whole {o:.2f} of {b}  mean {(m+o)/2:.2f}")
