"""Second round: choose settings on the seen answers, or `--score` the ones in settings2.json once on the fresh answers.
`--combined` applies the same settings to both sets after the third round's mask."""
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
import itertools
import json
import sys

import numpy as np

from common import MIN_POINTS, RUNS
from segment import height_above_ground
from split import Params, split

WHOLE = 0.85


def load(which):
    return [r for r in json.loads((RUNS/f"answers-{which}.json").read_text())
            if r["state"] == "ok" and r["answer"] in ("MERGED", "ONE_TREE")]


def outcome(which, r, params, above_ground=False):
    """'gone', 'whole' or 'split', and the size of each final piece's share of the reviewed tree."""
    d = np.load(RUNS/f"answers-{which}"/f"{r['id']}.npz")
    rows, own = d["rows"], d["own"]
    if own.sum() < max(MIN_POINTS, d["original"]/2):
        return "gone", []
    if above_ground:
        rows = np.column_stack((rows[:, :3], height_above_ground(rows[:, 1:])))
    final = np.zeros(len(rows), int)
    n = 0
    for s in np.unique(rows[:, 0]):
        k = rows[:, 0] == s
        lab = split(rows[k, 1:], params, above_ground)
        final[k] = lab+n
        n += lab.max()+1
    c = np.unique(final[own], return_counts=True)[1]
    return ("whole" if c.max() >= WHOLE*c.sum() else "split"), sorted(c.tolist(), reverse=True)


def grade(job):
    which, params, rec, *how = job
    o = [(r, outcome(which, r, params, *how)[0]) for r in rec]
    merged = [s == "split" for r, s in o if r["answer"] == "MERGED"]
    one = [s == "whole" for r, s in o if r["answer"] == "ONE_TREE"]
    wide = [s == "whole" for r, s in o if r["answer"] == "ONE_TREE" and r["width_m"] > 10]
    return params, sum(merged), len(merged), sum(one), len(one), sum(wide), len(wide)


if __name__ == "__main__":
    if "--combined" in sys.argv:
        params = Params(**json.loads((RUNS/"settings2.json").read_text()))
        for which in ("seen-combined", "fresh-combined"):
            _, *n = grade((which, params, load(which), "--above-ground" in sys.argv))
            print(which, "merged split %d/%d  one tree whole %d/%d  wide whole %d/%d" % tuple(n))
            print("   gone:", [(r["id"], r["answer"]) for r in load(which) if outcome(which, r, params, "--above-ground" in sys.argv)[0] == "gone"])
        sys.exit()
    if "--score" in sys.argv:
        params = Params(**json.loads((RUNS/"settings2.json").read_text()))
        print(grade(("fresh", params, load("fresh"))))
        for r in load("fresh"):
            print(r["id"], r["tile"], r["answer"], r["width_m"], round(r["h"], 1), *outcome("fresh", r, params))
        sys.exit()
    rec = load("seen")
    grid = [Params(s, p, d, 50, dk, pk) for s, p, d, dk, pk in itertools.product(
        (0.7, 1.0, 1.5), (0.2, 0.3, 0.5), (1.0, 2.0, 3.0), (0.0, 0.1, 0.2, 0.3), (0.0, 0.02, 0.05, 0.1))]
    with ProcessPoolExecutor(8) as pool:
        out = list(pool.map(grade, [("seen", g, rec) for g in grid], chunksize=4))
    out.sort(key=lambda t: (-(t[1]/t[2]+t[3]/t[4]), -t[5], -t[0].distance_per_m, -t[0].prominence_per_m))
    for p, a, b, c, d, e, f in out[:20]:
        print(f"merged split {a}/{b}  whole {c}/{d}  wide whole {e}/{f}  ", asdict(p))
