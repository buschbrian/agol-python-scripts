"""Leftover building cases, treetop-free pieces and a before/after picture for one tile."""
import sys

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import rasterio
from rasterio.windows import from_bounds
import shapely

from common import CACHE, OUTLINES, RUNS, core
from compare import measure

tile, dest, second = sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "masked-split"
old, _ = measure("october", tile)
new, _ = measure(second, tile)
b = core(tile)
foot = gpd.read_file(OUTLINES, layer="footprints", bbox=b).geometry.values
roofs = shapely.union_all(np.asarray(foot))
f = new[new.roof_flag]
print("leftover", len(f), "heights", f.height_m.quantile([.1, .5, .9]).round(1).tolist(), "overlap", f.over.quantile([.1, .5, .9]).round(2).tolist(),
      "points", f.points.quantile([.1, .5, .9]).tolist(), "from split segments", int((f.pieces > 1).sum()))
z = new[new.tops == 0]
print("no treetop", len(z), "from split segments", int((z.pieces > 1).sum()), "points", z.points.quantile([.1, .5, .9]).tolist(),
      "width", z.width_m.quantile([.1, .5, .9]).round(1).tolist())
print("pieces per segment", new.groupby("segment").pieces.first().clip(upper=8).value_counts().sort_index().to_dict())
print("under 100 returns", int((new.points < 100).sum()), "of", len(new), "; october", int((old.points < 100).sum()), "of", len(old))
with rasterio.open(CACHE/"cogs"/"chm_m.tif") as src:
    # The 160 m square with the most house-sized outlines.
    half = 80
    house = shapely.centroid(np.array([g for g in foot if 80 < g.area < 350]))
    hx, hy = shapely.get_x(house), shapely.get_y(house)
    cx, cy = max(((x, y) for x in range(b[0]+half, b[2]-half+1, 20) for y in range(b[1]+half, b[3]-half+1, 20)),
                 key=lambda c: int(((abs(hx-c[0]) < half) & (abs(hy-c[1]) < half)).sum()))
    ext = cx-half, cy-half, cx+half, cy+half
    chm = src.read(1, window=from_bounds(*ext, src.transform), masked=True)
fig, ax = plt.subplots(1, 2, figsize=(20, 10.6))
for a, d, name in ((ax[0], old, "October method"), (ax[1], new, "New method: roofs masked, crowns split")):
    a.imshow(np.ma.masked_less(chm, 2), extent=(ext[0], ext[2], ext[1], ext[3]), cmap="Greens", vmin=0, vmax=22)
    gpd.GeoSeries(foot).plot(ax=a, color="#c9cdd3", zorder=1.5, alpha=.85, aspect=None)
    here = d[d.top_x.between(ext[0], ext[2]) & d.top_y.between(ext[1], ext[3])]
    for h, flag in zip(shapely.from_wkb(here.outline.to_numpy()), here.roof_flag):
        a.plot(*h.exterior.xy, color="#d1361f" if flag else "#1b3f73", lw=1.4, zorder=3)
    a.set(xlim=(ext[0], ext[2]), ylim=(ext[1], ext[3]), xticks=[], yticks=[])
    a.set_title(f"{name}: {len(here)} models here (red: over a building)", fontsize=15, family="Helvetica")
plt.tight_layout()
plt.savefig(dest, dpi=75)
