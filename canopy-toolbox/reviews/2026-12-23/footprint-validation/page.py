"""Make the before-and-after review page for the repaired outlines.

    python -B page.py      needs repair.py's draft; writes cftree-runs/footprints/review/ (outside Git)

Pictures come from the 2023 points: their stored colour, and their height. Pages carry outline IDs and positions, no addresses.
"""
import base64
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import sys

import geopandas as gpd
import laspy
import matplotlib
import numpy as np
from scipy import ndimage
import shapely

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check import HERE, OUT, OUTLINES  # noqa: E402
from repair import DRAFT  # noqa: E402
from surface import tiles  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

CELL = .25
PAGE = OUT/"review"
BIG = 100
PACK = 8     # items per picture file; page.html uses the same number
DECKS = [(426540, 4504109), (426278, 4504315), (426501, 4504252), (427898, 4506201), (427433, 4504295), (427469, 4504292)]
MISSING = [("Structure 1", 428860, 4502875, 24), ("Structure 2, possibly a fabric building", 424018, 4504099, 16)]


def crop(args):
    path, boxes = args
    out = [(key, []) for key, _ in boxes]
    with laspy.open(path) as f:
        for pts in f.chunk_iterator(3_000_000):
            pts = pts[np.asarray(pts.return_number) == 1]
            x, y = np.asarray(pts.x), np.asarray(pts.y)
            for (_, got), (_, (x0, y0, x1, y1)) in zip(out, boxes):
                m = (x >= x0) & (x < x1) & (y > y0) & (y <= y1)
                if m.any():
                    got.append(np.c_[x[m], y[m], np.asarray(pts.z)[m], np.c_[pts.red[m], pts.green[m], pts.blue[m]]/65280].astype("float64"))
    return [(key, np.vstack(got)) for key, got in out if got]


def draw(name, p, box, before, after, piece, folder=PAGE):
    x0, y0, x1, y1 = box
    w, h = int((x1 - x0)/CELL), int((y1 - y0)/CELL)
    c, r = np.minimum(((p[:, 0] - x0)/CELL).astype(int), w - 1), np.minimum(((y1 - p[:, 1])/CELL).astype(int), h - 1)
    o = np.argsort(p[:, 2])
    z, rgb = np.full((h, w), np.nan), np.zeros((h, w, 3))
    z[r[o], c[o]], rgb[r[o], c[o]] = p[o, 2], p[o, 3:]
    gone = np.isnan(z)
    if not gone.all():
        i = ndimage.distance_transform_edt(gone, return_distances=False, return_indices=True)
        z, rgb = z[tuple(i)], rgb[tuple(i)]
    smooth = ndimage.median_filter(z, 3)
    gy, gx = np.gradient(smooth, CELL)
    low, high = np.percentile(smooth, [2, 98])
    tone = np.clip(.45 + .4*(smooth - low)/max(high - low, 3) + .12*np.clip(gx - gy, -2, 2), 0, 1)
    sides = (np.clip(rgb*1.15, 0, 1), before), (np.dstack([tone]*3), after)
    for side, (im, shapes) in zip("ab", sides):
        fig = plt.figure(figsize=(8, 8*h/w))
        ax = fig.add_axes((0, 0, 1, 1))
        ax.imshow(im, extent=(x0, x1, y0, y1), aspect="auto")
        s = gpd.GeoSeries(shapes)
        if len(s):
            s.boundary.plot(ax=ax, color="black", lw=4, aspect=None)
            s.boundary.plot(ax=ax, color="#ffd400", lw=2.2, aspect=None)
        if piece is not None:
            gpd.GeoSeries([piece]).boundary.plot(ax=ax, color="white", lw=4.6, aspect=None)
            gpd.GeoSeries([piece]).boundary.plot(ax=ax, color="#d4006a", lw=2.8, ls="--", aspect=None)
        ax.set(xlim=(x0, x1), ylim=(y0, y1))
        ax.axis("off")
        fig.savefig(folder/"img"/f"{name}-{side}.jpg", dpi=100, pil_kwargs=dict(quality=82))
        plt.close(fig)


def frame(g, extra=8, least=36):
    x0, y0, x1, y1 = g.bounds
    half = max(x1 - x0, y1 - y0, least)/2 + extra
    cx, cy = (x0 + x1)/2, (y0 + y1)/2
    return cx - half, cy - half, cx + half, cy + half


def items(old, new):
    rows = []
    fixed = new[new.REPAIR_M2 >= BIG].sort_values("REPAIR_M2", ascending=False)
    for _, r in fixed.iterrows():
        rows.append(dict(id=r.BLDG_ID, kind="repaired", m2=r.REPAIR_M2, box=frame(r.geometry), at=r.geometry.representative_point(), piece=None))
    side = gpd.read_file(OUT/"check.gpkg", layer="roof_outside")
    side = side[(side.kind == "beside an outline") & (side.area_m2 >= 42)].sort_values("area_m2", ascending=False)
    deck = np.array([min(np.hypot(g.representative_point().x - x, g.representative_point().y - y) for x, y in DECKS) < 3 for g in side.geometry])
    assert deck.sum() == len(DECKS), deck.sum()
    near = shapely.STRtree(old.geometry.values).query_nearest(side.geometry.values[~deck], all_matches=False)[1]
    for k, (g, a, j) in enumerate(zip(side.geometry[~deck], side.area_m2[~deck], near), 1):
        rows.append(dict(id=f"P{k:02d}", kind="possible", m2=a, box=frame(g, 14), at=g.representative_point(), piece=g, by=old.BLDG_ID[j]))
    for k, (name, x, y, half) in enumerate(MISSING, 1):
        rows.append(dict(id=f"M{k}", kind="missing", name=name, m2=None, box=(x - half, y - half, x + half, y + half), at=shapely.Point(x, y), piece=None))
    return rows


def main():
    old, new = gpd.read_file(OUTLINES, layer="footprints"), gpd.read_file(DRAFT, layer="footprints")
    write(items(old, new), old, new, PAGE)


def write(rows, old, new, folder):
    """Draw both pictures of every row and write the page's files into a folder."""
    found, jobs = tiles(), {}
    for k, r in enumerate(rows):
        x0, y0, x1, y1 = r["box"]
        for tx in range(int(x0//1000), int(x1//1000) + 1):
            for ty in range(int(y0//1000), int(y1//1000) + 1):
                name = f"12TVL{tx - 400:02d}{ty - 4500:02d}"
                if name in found:
                    jobs.setdefault(found[name], []).append((k, r["box"]))
    parts = {}
    with ProcessPoolExecutor(4) as pool:
        for got in pool.map(crop, jobs.items()):
            for k, p in got:
                parts.setdefault(k, []).append(p)
    ot, nt = old.sindex, new.sindex
    where = gpd.GeoSeries([r["at"] for r in rows], crs=old.crs).to_crs(4326)
    data, draws = [], []
    for k, r in enumerate(rows):
        b, a = old.geometry.iloc[ot.intersection(r["box"])], new.geometry.iloc[nt.intersection(r["box"])]
        area = "" if r["m2"] is None else f'{r["m2"]*10.7639104:,.0f} sq ft'
        title = {"repaired": f'{r["id"]}: {area} of roof filled', "possible": f'{r["id"]}: {area} beside {r.get("by")}',
                 "missing": r.get("name")}.get(r["kind"], r.get("name"))
        data.append(dict(id=r["id"], kind=r["kind"], title=title, ask=r.get("ask"), lat=round(where[k].y, 6), lon=round(where[k].x, 6)))
        draws.append((r["id"], np.vstack(parts[k]), r["box"], b, a, r["piece"], folder))
    (folder/"img").mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(4) as pool:
        list(pool.map(draw, *zip(*draws)))
    for n in range(0, len(data), PACK):
        pack = {f'{d["id"]}-{s}': base64.b64encode((folder/"img"/f'{d["id"]}-{s}.jpg').read_bytes()).decode() for d in data[n:n + PACK] for s in "ab"}
        (folder/f"pack-{n//PACK}.json").write_text(json.dumps(pack, indent=0))
    (folder/"items.json").write_text("[\n" + ",\n".join(json.dumps(d) for d in data) + "\n]\n")
    (folder/"index.html").write_text((HERE/"page.html").read_text())
    print({q: sum(r["kind"] == q for r in rows) for q in dict.fromkeys(r["kind"] for r in rows)})


if __name__ == "__main__":
    main()
