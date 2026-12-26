"""Stage vegetation returns and run CFTree's own segmentation for one tile with a 100 m halo.

    segment.py TILE VARIANT        VARIANT: october (unchanged method), masked (everything inside a building outline removed
                                   first) or roofed (removed only up to 2 m above the roof returns beneath)

Same filter as October: combined classes 3/4/5, not withheld, synthetic or overlap, 2 m or more above the terrain.
"""
import json
import subprocess
import sys
import time

import laspy
import numpy as np
import rasterio
from rasterio.features import rasterize
from rasterio.windows import from_bounds

from common import CFTREE, HALO, OUTLINES, RUNS, TERRAIN, core, neighbors, source


def stage(tile):
    """All candidate vegetation of one tile: x, y, z, height above ground."""
    out = RUNS/"staged"/f"{tile}.npy"
    if out.exists():
        return np.load(out, mmap_mode="r")
    out.parent.mkdir(parents=True, exist_ok=True)
    laz, npy = source(tile)
    classes = np.load(npy, allow_pickle=False)
    with rasterio.open(TERRAIN) as src:
        w = from_bounds(*core(tile), src.transform).round_offsets().round_lengths()
        dem = src.read(1, window=w, boundless=True, masked=True).filled(np.nan)
        t = src.window_transform(w)
    dem[~np.isfinite(dem) | (dem < -1e6)] = np.nan
    parts, seen = [], 0
    with laspy.open(laz) as f:
        assert f.header.point_count == len(classes), tile
        for c in f.chunk_iterator(2_000_000):
            cls = classes[seen:seen+len(c)]
            seen += len(c)
            keep = np.isin(cls, [3, 4, 5])
            for flag in (c.withheld, c.overlap, c.synthetic):
                keep &= ~np.asarray(flag, dtype=bool)
            x, y, z = (np.asarray(v)[keep] for v in (c.x, c.y, c.z))
            col, row = np.floor((x-t.c)/t.a).astype(int), np.floor((y-t.f)/t.e).astype(int)
            ok = (row >= 0) & (row < dem.shape[0]) & (col >= 0) & (col < dem.shape[1])
            x, y, z, h = x[ok], y[ok], z[ok], z[ok]-dem[row[ok], col[ok]]
            ok = h >= 2.0
            parts.append(np.column_stack((x[ok], y[ok], z[ok], h[ok])))
    pts = np.concatenate(parts)
    tmp = out.with_suffix(".tmp.npy")
    np.save(tmp, pts)
    tmp.rename(out)
    return pts


def height_above_ground(p):
    """Height of each return above the terrain cell it falls in, as in stage()."""
    with rasterio.open(TERRAIN) as src:
        w = from_bounds(p[:, 0].min()-1, p[:, 1].min()-1, p[:, 0].max()+1, p[:, 1].max()+1, src.transform)
        w = w.round_offsets().round_lengths(op="ceil")
        dem, t = src.read(1, window=w, boundless=True, masked=True).filled(np.nan), src.window_transform(w)
    col, row = np.floor((p[:, 0]-t.c)/t.a).astype(int), np.floor((p[:, 1]-t.f)/t.e).astype(int)
    h = p[:, 2]-dem[np.clip(row, 0, dem.shape[0]-1), np.clip(col, 0, dem.shape[1]-1)]
    assert np.isfinite(h).all() and h.min() > 1.99
    return h


def building_mask(bounds, res=0.25):
    import geopandas as gpd
    g = gpd.read_file(OUTLINES, layer="footprints", bbox=tuple(bounds))
    shape = round((bounds[3]-bounds[1])/res), round((bounds[2]-bounds[0])/res)
    t = rasterio.transform.from_origin(bounds[0], bounds[3], res, res)
    return rasterize(g.geometry, shape, transform=t, dtype="uint8").astype(bool), g


def roof(tile):
    """Top of the building returns per 1 m cell (m, NAVD88), NaN where there are none. Row 0 is the south edge."""
    out = RUNS/"roofs"/f"{tile}.npy"
    if out.exists():
        return np.load(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    laz, npy = source(tile)
    building = np.load(npy, allow_pickle=False) == 6
    x0, y0, _, _ = core(tile)
    top, seen = np.full((1000, 1000), -np.inf), 0
    with laspy.open(laz) as f:
        for c in f.chunk_iterator(2_000_000):
            keep = building[seen:seen+len(c)] & ~np.asarray(c.withheld, dtype=bool)
            seen += len(c)
            col, row = (np.clip((np.asarray(v)[keep]-o).astype(int), 0, 999) for v, o in ((c.x, x0), (c.y, y0)))
            np.maximum.at(top, (row, col), np.asarray(c.z)[keep])
    top[~np.isfinite(top)] = np.nan
    np.save(out.with_suffix(".tmp.npy"), top)
    out.with_suffix(".tmp.npy").rename(out)
    return top


def outside(pts, b):
    """Returns outside every building outline."""
    mask, _ = building_mask(b)
    col, row = ((pts[:, 0]-b[0])/0.25).astype(int), ((b[3]-pts[:, 1])/0.25).astype(int)
    return ~mask[np.clip(row, 0, mask.shape[0]-1), np.clip(col, 0, mask.shape[1]-1)]


def above_or_outside(pts, b, clearance=2.0):
    """Returns to keep: outside every building outline, or this far above the highest roof within about 1.5 m."""
    from scipy import ndimage
    w, s = int(np.floor(b[0])), int(np.floor(b[1]))
    grid = np.full((int(np.ceil(b[3]))-s, int(np.ceil(b[2]))-w), np.nan)
    for x in range(w//1000, (w+grid.shape[1]-1)//1000+1):
        for y in range(s//1000, (s+grid.shape[0]-1)//1000+1):
            t = f"12TVL{x-400:02d}{y-4500:02d}"
            if source(t):
                a, c = max(w, x*1000), max(s, y*1000)
                e, n = min(w+grid.shape[1], x*1000+1000), min(s+grid.shape[0], y*1000+1000)
                grid[c-s:n-s, a-w:e-w] = roof(t)[c-y*1000:n-y*1000, a-x*1000:e-x*1000]
    known = np.isfinite(grid)
    high = ndimage.maximum_filter(np.where(known, grid, -np.inf), 3)
    known = np.isfinite(high)
    if known.any():
        high = high[tuple(ndimage.distance_transform_edt(~known, return_distances=False, return_indices=True))]
    else:
        high[:] = np.inf
    mask, _ = building_mask(b)
    col, row = ((pts[:, 0]-b[0])/0.25).astype(int), ((b[3]-pts[:, 1])/0.25).astype(int)
    inside = mask[np.clip(row, 0, mask.shape[0]-1), np.clip(col, 0, mask.shape[1]-1)]
    return ~inside | (pts[:, 2] >= high[(pts[:, 1]-s).astype(int), (pts[:, 0]-w).astype(int)]+clearance)


def segment(tile, variant):
    out = RUNS/variant/tile
    out.mkdir(parents=True, exist_ok=True)
    seg = out/"segments.npy"
    if seg.exists():
        return
    start = time.monotonic()
    x0, y0, x1, y1 = core(tile)
    b = x0-HALO, y0-HALO, x1+HALO, y1+HALO
    parts, missing = [], []
    for n in neighbors(tile):
        if source(n) is None:
            missing.append(n)
            continue
        p = stage(n)
        parts.append(np.asarray(p[(p[:, 0] >= b[0]) & (p[:, 0] < b[2]) & (p[:, 1] >= b[1]) & (p[:, 1] < b[3])]))
    pts = np.concatenate(parts)
    before = len(pts)
    if variant == "roofed":
        pts = pts[above_or_outside(pts, b)]
    elif variant == "masked":
        pts = pts[outside(pts, b)]
    staged = time.monotonic()
    xyz, txt = out/"vegetation.xyz", out/"segmentation.xyz"
    np.savetxt(xyz, pts[:, :3], fmt="%.6f")
    with open(out/"segmentation.log", "w") as log:
        subprocess.run(["/usr/bin/time", "-l", str(CFTREE/"separate"), str(xyz), str(txt), "2.5", "1.5", "3"], stdout=log,
                       stderr=log, check=True)
    peak = next(int(line.split()[0]) for line in open(out/"segmentation.log") if "maximum resident" in line)
    rows = np.loadtxt(txt, ndmin=2)
    assert rows.shape[1] == 4 and np.isfinite(rows).all()
    np.save(seg, rows[np.argsort(rows[:, 0], kind="stable")])
    xyz.unlink()
    txt.unlink()
    record = dict(tile=tile, variant=variant, points=before, points_used=len(pts), segmented=len(rows),
                  segments=len(np.unique(rows[:, 0])), missing_neighbors=missing, peak_memory_gb=round(peak/1e9, 2),
                  stage_seconds=round(staged-start), total_seconds=round(time.monotonic()-start))
    (out/"segment.json").write_text(json.dumps(record, indent=1)+"\n")
    print(json.dumps(record), flush=True)


if __name__ == "__main__":
    segment(sys.argv[1], sys.argv[2])
