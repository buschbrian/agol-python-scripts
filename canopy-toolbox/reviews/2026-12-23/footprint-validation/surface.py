"""Citywide 0.5 m evidence rasters from the raw returns, using no point classes and no building outlines.

    python -B surface.py [--jobs 6]     writes cftree-runs/footprints/evidence.npz

height: highest first return above the terrain, decimetres (0-255). count: first returns.
split: share of first returns whose pulse went on to a second surface, percent (leaves split pulses; roofs rarely do).
rough: median bend of the surface over 3x3 cells, centimetres. floor: lowest return of any kind above the terrain, decimetres; a roof under leaves keeps it high. ndvi: mean of the point colours, 0-200 for -1 to 1.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import sys
import time

import laspy
import numpy as np
import rasterio
from rasterio.windows import Window
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"cftree-run2"))
from common import CACHE, RUNS, TERRAIN, core  # noqa: E402

OUT = RUNS/"footprints"
SIZE = 2000
BAD = (7, 18)
NONE = 255


def tiles():
    found = {}
    for folder in (CACHE/"tiles", CACHE/"road-alignment", RUNS/"tiles"):
        for p in folder.glob("*-consensus.laz"):
            found.setdefault(p.name[:9], p)
    return found


def bend(z):
    """Largest departure from a straight line through each cell in four directions; zero on any plane."""
    p = np.pad(z, 1, constant_values=np.nan)
    mid = p[1:-1, 1:-1]
    pairs = ((p[1:-1, :-2], p[1:-1, 2:]), (p[:-2, 1:-1], p[2:, 1:-1]), (p[:-2, :-2], p[2:, 2:]), (p[:-2, 2:], p[2:, :-2]))
    b = np.stack([np.abs(a + c - 2*mid)/2 for a, c in pairs])
    return np.where(np.isnan(b).all(0), np.nan, np.nanmax(np.where(np.isnan(b), -1, b), 0))


def tile(args):
    name, path = args
    x0, y0, x1, y1 = core(name)
    n = SIZE*SIZE
    top, deep = np.full(n, -np.inf), np.full(n, np.inf)
    count, split = np.zeros(n), np.zeros(n)
    red, nir = np.zeros(n), np.zeros(n)
    with laspy.open(path) as f:
        for c in f.chunk_iterator(6_000_000):
            x, y = np.asarray(c.x), np.asarray(c.y)
            ok = ~np.asarray(c.withheld, bool) & ~np.asarray(c.synthetic, bool)
            ok &= ~np.isin(np.asarray(c.MajorityClassification), BAD) & (x >= x0) & (x < x1) & (y > y0) & (y <= y1)
            cell = ((y1 - y[ok])*2).astype(int)*SIZE + ((x[ok] - x0)*2).astype(int)
            np.minimum.at(deep, cell, np.asarray(c.z)[ok])
            ok &= np.asarray(c.return_number) == 1
            cell = ((y1 - y[ok])*2).astype(int)*SIZE + ((x[ok] - x0)*2).astype(int)
            np.maximum.at(top, cell, np.asarray(c.z)[ok])
            count += np.bincount(cell, minlength=n)
            split += np.bincount(cell, np.asarray(c.number_of_returns)[ok] > 1, minlength=n)
            red += np.bincount(cell, np.asarray(c.red)[ok].astype(float), minlength=n)
            nir += np.bincount(cell, np.asarray(c.nir)[ok].astype(float), minlength=n)
    with rasterio.open(TERRAIN) as src:
        col, row = round((x0 - src.transform.c)*2), round((src.transform.f - y1)*2)
        ground = src.read(1, window=Window(col, row, SIZE, SIZE), boundless=True, masked=True).filled(np.nan)
    shape = (SIZE, SIZE)
    seen = count > 0
    z = np.where(seen, top, np.nan).reshape(shape)
    low = np.where(np.isfinite(deep), deep, np.nan).reshape(shape)
    b = bend(z)
    rough = ndimage.median_filter(np.where(np.isnan(b), 9, b), 3)
    share = np.divide(split, count, out=np.zeros(n), where=seen)
    green = np.divide(nir - red, nir + red, out=np.zeros(n), where=(nir + red) > 0)
    known = seen.reshape(shape) & ~np.isnan(ground)
    byte = lambda a: np.where(known, np.clip(np.round(np.nan_to_num(a)), 0, 254), NONE).astype(np.uint8)
    return name, dict(height=byte((z - ground)*10), floor=byte((low - ground)*10), split=byte(share.reshape(shape)*100), rough=byte(rough*100),
                      ndvi=byte((green.reshape(shape) + 1)*100), count=np.minimum(count, 254).reshape(shape).astype(np.uint8))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", type=int, default=6)
    jobs = ap.parse_args().jobs
    found = tiles()
    with rasterio.open(TERRAIN) as src:
        shape, left, topy = src.shape, src.transform.c, src.transform.f
    mosaic = {k: np.full(shape, 0 if k == "count" else NONE, np.uint8) for k in ("height", "floor", "split", "rough", "ndvi", "count")}
    t = time.time()
    with ProcessPoolExecutor(jobs) as pool:
        for k, (name, got) in enumerate(pool.map(tile, sorted(found.items())), 1):
            x0, _, _, y1 = core(name)
            c, r = round((x0 - left)*2), round((topy - y1)*2)
            r0, c0, r1, c1 = max(r, 0), max(c, 0), min(r + SIZE, shape[0]), min(c + SIZE, shape[1])
            if r0 < r1 and c0 < c1:
                for key, a in got.items():
                    mosaic[key][r0:r1, c0:c1] = a[r0 - r:r1 - r, c0 - c:c1 - c]
            print(f"{k}/{len(found)} {name} {time.time() - t:.0f} s", flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    np.savez(OUT/"evidence.npz", left=left, top=topy, **mosaic)


if __name__ == "__main__":
    main()
