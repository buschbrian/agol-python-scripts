"""Find Brian's reviewed sample trees on the local tiles. An October model id is a hash of its highest return, so hash returns."""
from concurrent.futures import ProcessPoolExecutor
import csv
import hashlib
import json
import uuid

import numpy as np

from common import ANSWERS, CACHE, RUNS, source
from segment import stage

NS = uuid.NAMESPACE_URL.bytes
PREFIX = b"millcreek-cftree-v1:6341:"


def wanted():
    with ANSWERS.open(encoding="utf-8") as f:
        return {r["ITEM_ID"][2:]: r["ANSWER"] for r in csv.DictReader(f) if r["QUEUE"] == "trees" and r["GROUP"] == "sample"}


def scan(tile):
    keys = {bytes.fromhex(k): k for k in wanted()}
    p, hits = stage(tile), []
    for x, y, z, h in np.asarray(p).tolist():
        d = hashlib.sha1(NS+PREFIX+f"{x:.3f}:{y:.3f}:{z:.3f}".encode()).digest()[:4]
        if d in keys:
            hits.append(dict(id=keys[d], tile=tile, x=x, y=y, z=z, h=h))
    for r in hits:  # chance matches on 32 bits are rarely the highest return nearby
        near = np.hypot(p[:, 0]-r["x"], p[:, 1]-r["y"]) < 1.0
        r["below_local_top_m"] = round(float(p[near, 2].max()-r["z"]), 3)
    return hits, float(p[:, 2].max()), len(p)


if __name__ == "__main__":
    tiles = sorted({f.name[:9] for d in (CACHE/"tiles", RUNS/"tiles") for f in d.glob("*-consensus.laz")})
    tiles = [t for t in tiles if source(t)]
    with ProcessPoolExecutor(6) as pool:
        out = dict(zip(tiles, pool.map(scan, tiles)))
    ans = wanted()
    hits = [dict(r, answer=ans[r["id"]]) for h, _, _ in out.values() for r in h]
    (RUNS/"answered.json").write_text(json.dumps(dict(hits=hits, zmax={t: v[1] for t, v in out.items()}), indent=1))
    print("tiles", len(tiles), "returns", sum(v[2] for v in out.values()))
    for r in hits:
        print(r["id"], r["tile"], r["answer"], round(r["h"], 1), r["below_local_top_m"])
