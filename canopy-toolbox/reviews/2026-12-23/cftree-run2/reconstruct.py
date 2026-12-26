"""Crown and trunk models for one segmented tile, with October's geometry and checks.

    reconstruct.py TILE october|masked|roofed [--split [--above-ground RELIEF]] [--settings settings2.json] [--workers N]

Writes models.city.json.gz, models.parquet (outline, trunk, counts, labels) and reconstruct.json under cftree-runs/.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import gzip
import json
import os
import resource
import subprocess
import tempfile
import time
from pathlib import Path

for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ[name] = "1"
import numpy as np
import shapely
import trimesh

from common import CFTREE, HALO, MIN_POINTS, RUNS, TERRAIN, core
from pilot import geometry_metrics
from segment import height_above_ground
from run_city import model_id, owns
from split import Params, split
from src.reconstruction.construct_geometry import construct_lod3
from src.reconstruction.write_cityjson import add_tree, finalize_cityjson, init_cityjson


def label(height, area, width):
    if height < 3:
        return "SHRUB"
    if height < 6 and area >= 40 and height < 0.5*width:
        return "BRUSH"
    return "TREE"


def model(job):
    pts, tile, dtm, segment, pieces = job
    top = pts[np.lexsort((pts[:, 0], pts[:, 1], -pts[:, 2]))[0]]
    ident = model_id(top)
    rec = dict(id=ident, segment=segment, pieces=pieces, points=len(pts), top_x=top[0], top_y=top[1], top_z=top[2])
    try:
        offset = pts.mean(axis=0)
        with tempfile.TemporaryDirectory() as d:
            xyz, ply = Path(d)/"tree.xyz", Path(d)/"crown.ply"
            np.savetxt(xyz, pts-offset, fmt="%.6f")
            subprocess.run([str(CFTREE/"wrap"), str(xyz), "15", "50", str(ply)], capture_output=True, timeout=120, check=True)
            mesh = trimesh.load(str(ply), force="mesh")
        if not mesh.is_watertight or not np.isfinite(mesh.vertices).all():
            raise ValueError("Crown is not finite and closed")
        m = geometry_metrics(mesh, dtm, offset)
        g = construct_lod3(mesh, m, offset, gtid=ident, tile_id=tile)
        if len(g["components"]) != 2:
            raise ValueError("Crown and inferred trunk required")
        for c in g["components"]:
            c["lod"] = "3"
            t = trimesh.Trimesh(c["vertices_local"], c["faces"], process=False)
            if not t.is_watertight or not np.isfinite(t.vertices).all():
                raise ValueError("Component is not finite and closed")
        hull = shapely.convex_hull(shapely.multipoints(mesh.vertices[:, :2]+offset[:2]))
        base = m["trunk"]["base_xyz"]
        height, width = float(top[2]-base[2]), float(m["crown"]["CW_m"])
        rec.update(state="ok", height_m=height, width_m=width, area_m2=hull.area, trunk_x=base[0], trunk_y=base[1],
                   label=label(height, hull.area, width), outline=shapely.to_wkb(hull))
        g["attributes"].update(model="CFTree", validation="unvalidated planning estimate", vegetation=rec["label"],
                               height_m=height, crown_width_m=width, trunk_method="allometry and terrain; inferred, not measured")
        city = init_cityjson()
        add_tree(city, ident, g["components"], offset, g["attributes"])
        rec["city"] = gzip.compress(json.dumps(city, allow_nan=False, separators=(",", ":")).encode(), 1)
    except Exception as e:
        rec.update(state="rejected", reason=f"{type(e).__name__}: {e}"[:300])
    return rec


def pieces(job):
    """Modelable pieces of one segment whose highest return belongs to this tile."""
    pts, segment, box, params, h = job
    if h is not None:
        lab = split(np.column_stack((pts[:, :2], h)), params, True)
    else:
        lab = split(pts, params) if params else np.zeros(len(pts), int)
    out = []
    for k in range(lab.max()+1):
        q = pts[lab == k]
        top = q[np.lexsort((q[:, 0], q[:, 1], -q[:, 2]))[0]]
        if len(q) >= MIN_POINTS and owns(box, top):
            out.append((q, segment, int(lab.max()+1)))
    return out


def export(rows, path, tile):
    shard = init_cityjson()
    for r in rows:
        one = json.loads(gzip.decompress(r.pop("city")))
        shift = len(shard["vertices"])
        for geom in one["CityObjects"]["T_"+r["id"]]["geometry"]:
            geom["boundaries"] = [[[[i+shift for i in ring] for ring in face] for face in shell] for shell in geom["boundaries"]]
        shard["vertices"].extend(one["vertices"])
        shard["CityObjects"].update(one["CityObjects"])
    final = finalize_cityjson(shard, crs="EPSG:6341")
    final["metadata"].pop("presentLoDs", None)
    final["metadata"]["title"] = "Millcreek CFTree second-run draft "+tile
    with gzip.open(path, "wt", compresslevel=4) as f:
        json.dump(final, f, allow_nan=False, separators=(",", ":"))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("tile")
    p.add_argument("variant")
    p.add_argument("--split", action="store_true")
    p.add_argument("--above-ground", type=float, metavar="RELIEF",
                   help="split on height above the terrain where the ground under a segment rises this much (m); 0 for everywhere")
    p.add_argument("--out", help="output folder name under cftree-runs/, instead of VARIANT or VARIANT-split")
    p.add_argument("--settings", default="settings.json")
    p.add_argument("--workers", type=int, default=8)
    a = p.parse_args()
    import pandas as pd
    import rasterio
    from rasterio.windows import from_bounds
    start = time.monotonic()
    folder = RUNS/a.variant/a.tile
    out = RUNS/(a.out or a.variant+("-split" if a.split else ""))/a.tile
    out.mkdir(parents=True, exist_ok=True)
    params = Params(**json.loads((RUNS/a.settings).read_text())) if a.split else None
    box = core(a.tile)
    dtm = out/"terrain_m.tif"
    with rasterio.open(TERRAIN) as src:
        w = from_bounds(box[0]-HALO, box[1]-HALO, box[2]+HALO, box[3]+HALO, src.transform).round_offsets().round_lengths()
        dem, prof = src.read(1, window=w, boundless=True, masked=True), src.profile.copy()
        prof.update(width=dem.shape[1], height=dem.shape[0], transform=src.window_transform(w))
        with rasterio.open(dtm, "w", **prof) as dst:
            dst.write(dem.filled(src.nodata), 1)
    rows = np.load(folder/"segments.npy")
    ids, at, n = np.unique(rows[:, 0].astype(int), return_index=True, return_counts=True)
    h = height_above_ground(rows[:, 1:]) if a.above_ground is not None else None

    def slope_height(i, c):
        if h is None or np.ptp(rows[i:i+c, 3]-h[i:i+c]) < a.above_ground:
            return None
        return h[i:i+c]

    jobs = [(rows[i:i+c, 1:], int(s), box, params, slope_height(i, c)) for s, i, c in zip(ids, at, n) if c >= MIN_POINTS]
    with ProcessPoolExecutor(a.workers) as pool:
        parts = [q for r in pool.map(pieces, jobs, chunksize=16) for q in r]
        split_s = time.monotonic()-start
        # Largest first keeps the workers evenly loaded; the output is sorted by id.
        parts.sort(key=lambda q: -len(q[0]))
        rec = sorted(pool.map(model, [(q, a.tile, dtm, s, k) for q, s, k in parts], chunksize=4), key=lambda r: r["id"])
    ok = [r for r in rec if r["state"] == "ok"]
    assert len({r["id"] for r in rec}) == len(rec), "repeated model id"
    export(ok, out/"models.city.json.gz", a.tile)
    pd.DataFrame(rec).to_parquet(out/"models.parquet")
    peak = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss/1e9
    summary = dict(tile=a.tile, variant=out.parent.name, segments_modelable=len(jobs), models=len(ok), rejected=len(rec)-len(ok),
                   reasons=pd.Series([r["reason"] for r in rec if r["state"] != "ok"], dtype=str).value_counts().to_dict(),
                   labels=pd.Series([r["label"] for r in ok]).value_counts().to_dict(), split_seconds=round(split_s),
                   largest_worker_gb=round(peak, 2), seconds=round(time.monotonic()-start))
    (out/"reconstruct.json").write_text(json.dumps(summary, indent=1)+"\n")
    print(json.dumps(summary), flush=True)


if __name__ == "__main__":
    main()
