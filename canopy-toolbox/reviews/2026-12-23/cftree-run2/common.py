"""Shared inputs for the December 23, 2026 CFTree second-run test. Plain Python; reads only, except under cftree-runs/."""
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
RUNS = ROOT/"cftree-runs"
SCENES = Path(os.environ.get("MILLCREEK_LIDAR_SCENES", ROOT.parent/"millcreek-lidar-scenes"))/"data"
CACHE = SCENES/"cache"/"2023-salt-lake-valley"
CFTREE = SCENES/"tools"/"cftree"
TERRAIN = CACHE/"cogs"/"terrain_m.tif"
OUTLINES = CACHE/"urban-existing"/"footprints-20261110.gpkg"
TREETOPS = CACHE/"trees"/"city-treetops.csv"
ANSWERS = HERE.parents[1]/"2026-10-23"/"footprint-review"/"answers"/"footprint-review-answers.csv"
HALO = 100.0
MIN_POINTS = 50
sys.path[:0] = [str(HERE.parents[1]/"2026-10-25"/"cftree-city"), str(HERE.parents[1]/"2026-10-25"/"cftree-pilot"), str(CFTREE)]


def core(tile):
    x, y = 400000+int(tile[-4:-2])*1000, 4500000+int(tile[-2:])*1000
    return x, y, x+1000, y+1000


def source(tile):
    """(consensus laz, combined classes) from the scene cache, or this run's own downloads."""
    for folder in (CACHE/"tiles", RUNS/"tiles"):
        pair = folder/f"{tile}-consensus.laz", folder/f"{tile}-classes.npy"
        if all(p.exists() for p in pair):
            return pair
    return None


def neighbors(tile):
    x, y = int(tile[-4:-2]), int(tile[-2:])
    return [f"12TVL{x+i:02d}{y+j:02d}" for i in (-1, 0, 1) for j in (-1, 0, 1)]
