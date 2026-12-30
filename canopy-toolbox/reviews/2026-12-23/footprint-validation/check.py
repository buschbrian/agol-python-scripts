"""Check every November 10 outline against the raw-return evidence, then look for roofs outside all outlines.

    python -B check.py      needs surface.py's evidence.npz; writes cftree-runs/footprints/check.gpkg and summary.json

A cell is roof when it stands 2 m up, pulses stop there and the surface is smooth; leaf when it stands 2 m up and pulses
pass through, or it is rough and green; low when under 1 m. Where no roof shows, a building beneath leaves is told from a
tree by how much of the outline has a return near the ground within one cell. Verdicts are about the 2023 flight. They are not field checks.
"""
import json
from pathlib import Path
import sys

from affine import Affine
import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio.features as rf
from scipy import ndimage
import shapely

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"cftree-run2"))
from common import CACHE, OUTLINES, RUNS, TERRAIN  # noqa: E402,F401

OUT = RUNS/"footprints"
HERE = Path(__file__).resolve().parent
SEED = 20261223


def city_limit():
    """The city boundary, with rings inside another ring taken as holes."""
    out = []
    for f in json.loads((RUNS/"boundary.json").read_text())["features"]:
        rings = [shapely.make_valid(shapely.Polygon(np.asarray(r)[:, :2])) for r in f["geometry"]["rings"] if len(r) > 3]
        shape = shapely.Polygon()
        for r in sorted(rings, key=lambda r: -r.area):
            shape = shapely.symmetric_difference(shape, r)
        out.append(shape)
    city = shapely.union_all(out)
    shapely.prepare(city)
    return city


def classes(e):
    known = e["height"] < 255
    reached = known & (ndimage.minimum_filter(e["floor"], 3) < 10)
    high = known & (e["height"] >= 20)
    roof = high & (e["split"] < 50) & (e["rough"] < 20)
    leaf = high & ~roof & ((e["split"] >= 50) | ((e["rough"] >= 33) & (e["ndvi"] >= 110)))
    return known, known & (e["height"] < 10), roof, leaf, reached


def shares(ids, n, layers):
    known, low, roof, leaf, reached = layers
    count = lambda m: np.bincount(ids[m], minlength=n + 1)[1:]
    total, seen = count(ids > 0), count(known & (ids > 0))
    part = lambda m: np.divide(count(m & (ids > 0)), seen, out=np.zeros(n), where=seen > 0)
    return pd.DataFrame(dict(seen=np.divide(seen, total, out=np.zeros(n), where=total > 0), low=part(low), roof=part(roof),
                             leaf=part(leaf), ground=part(reached)))


def verdict(s):
    return np.select([s.seen < .5, s.low >= .5, s.roof >= .3, s.ground < .6, s.ground >= .8],
                     ["no data", "ground shows through", "roof", "covered, under leaves", "ground shows through"], "unsettled")


def decoys(g, taken, transform):
    """The same outlines moved 15 to 40 m in a random direction, kept when clear of every real outline."""
    rng = np.random.default_rng(SEED)
    a, d = rng.uniform(0, 2*np.pi, len(g)), rng.uniform(15, 40, len(g))
    moved = gpd.GeoSeries([shapely.affinity.translate(p, x, y) for p, x, y in zip(g.geometry, d*np.cos(a), d*np.sin(a))])
    hit = shapely.STRtree(g.geometry.values).query(moved.values, "intersects")[0]
    keep = np.ones(len(g), bool)
    keep[hit] = False
    return moved[keep].reset_index(drop=True)


def holes(g, shape, transform, layers):
    """Holes in outlines that no other outline fills, with what stands in them."""
    ring = [(i, shapely.Polygon(r)) for i, p in enumerate(g.geometry) for q in shapely.get_parts(p) for r in q.interiors]
    tree, rows = shapely.STRtree(g.geometry.values), []
    for i, p in ring:
        left = p.difference(shapely.union_all(g.geometry.values[tree.query(p, "intersects")]))
        if left.area >= 2:
            rows.append((i, left))
    h = gpd.GeoDataFrame(dict(BLDG_ID=g.BLDG_ID.values[[i for i, _ in rows]]), geometry=[p for _, p in rows], crs=g.crs)
    s = shares(rf.rasterize(zip(h.geometry, range(1, len(h) + 1)), shape, transform=transform, dtype="int32"), len(h), layers)
    h = pd.concat([h, s.round(3)], axis=1)
    h["area_m2"] = h.area.round(1)
    h["holds"] = np.select([h.low >= .5, h.roof >= .3], ["open ground", "roof"], "unclear")
    return h, len(ring)


def drops(geoms, height, transform):
    """Metres each piece sits below the surface standing within 3 m around it."""
    out = []
    for p in geoms:
        x0, y0, x1, y1 = p.buffer(4).bounds
        c, r = int((x0 - transform.c)*2), int((transform.f - y1)*2)
        a = height[max(r, 0):int((transform.f - y0)*2), max(c, 0):int((x1 - transform.c)*2)].astype(float)/10
        t = Affine(.5, 0, transform.c + max(c, 0)/2, 0, -.5, transform.f - max(r, 0)/2)
        on = lambda q: rf.rasterize([q], a.shape, transform=t).astype(bool) & (a < 25.5) & (a >= 2)
        inside, around = a[on(p)], a[on(p.buffer(3).difference(p.buffer(.5)))]
        out.append(np.median(around) - np.median(inside) if len(inside) and len(around) else np.nan)
    return np.round(out, 1)


def fix_list(g, checked, hole, miss):
    near = shapely.STRtree(g.geometry.values)
    roof = hole[hole.holds.isin(["roof", "lower level"])]
    side = miss[(miss.kind == "beside an outline") & (miss.area_m2 >= 42)]
    owner = g.BLDG_ID.values[near.query_nearest(side.geometry.values, all_matches=False)[1]]
    row = lambda q, issue, ids, m2: pd.DataFrame(dict(issue=issue, BLDG_ID=ids, m2=m2, x=q.representative_point().x,
                                                      y=q.representative_point().y))
    parts = [row(roof, roof.holds.map({"roof": "roof missing inside", "lower level": "lower level inside"}).values, roof.BLDG_ID.values,
                 roof.area_m2.values).assign(drop_m=roof.drop_m.values),
             row(side, "surface beside", owner, side.area_m2.values).assign(drop_m=side.drop_m.values)]
    parts += [row(q, v, q.BLDG_ID.values, q.AREA_M2.values) for v, q in checked.groupby("verdict")
              if v not in ("roof", "covered, under leaves")]
    t = pd.concat(parts).sort_values(["issue", "m2"], ascending=[True, False]).round(1)
    t.to_csv(HERE/"fix-list.csv", index=False)
    return t


def main():
    e = np.load(OUT/"evidence.npz")
    left, top = float(e["left"]), float(e["top"])
    e = {k: e[k] for k in ("height", "floor", "split", "rough", "ndvi")}
    shape, transform = e["height"].shape, Affine(.5, 0, left, 0, -.5, top)
    burn = lambda geoms: rf.rasterize(zip(geoms, range(1, len(geoms) + 1)), shape, transform=transform, dtype="int32")
    g = gpd.read_file(OUTLINES, layer="footprints")
    layers = classes(e)
    roof = layers[2]
    ids = burn(g.geometry)
    s = shares(ids, len(g), layers)
    s["verdict"] = verdict(s)
    thin = np.array([p.buffer(-.5).area < .15*p.area for p in g.geometry]) & (g.area.values >= 5)
    s.loc[thin, "verdict"] = "thin strip"
    hole, rings = holes(g, shape, transform, layers)
    hole["drop_m"] = drops(hole.geometry, e["height"], transform)
    hole.loc[(hole.holds == "roof") & (hole.drop_m > 3), "holds"] = "lower level"
    fake = decoys(g, ids, transform)
    f = shares(burn(fake), len(fake), layers)
    f["verdict"] = verdict(f)
    f["big"] = fake.area.values >= 42

    # Roof surface outside every outline, opened by 1 m so eaves and wires fall away.
    outside = roof & ~ndimage.binary_dilation(ids > 0, iterations=2)
    outside = ndimage.binary_opening(outside, np.ones((4, 4), bool))
    lab, n = ndimage.label(outside)
    size = np.bincount(lab.ravel())
    size[0] = 0
    keep = size*.25 >= 10
    lab = np.where(keep[lab], lab, 0)
    found = [(shapely.geometry.shape(p), int(v)) for p, v in rf.shapes(lab.astype("int32"), mask=lab > 0, transform=transform)]
    miss = gpd.GeoDataFrame(dict(lab=[v for _, v in found]), geometry=[p for p, _ in found], crs=g.crs).dissolve("lab").reset_index()
    at = lab[lab > 0]
    mean = lambda a: (np.bincount(at, a[lab > 0].astype(float), minlength=n + 1)/np.maximum(size, 1))[miss.lab]
    miss["height_m"], miss["ndvi"] = mean(e["height"])/10, mean(e["ndvi"])/100 - 1
    miss["area_m2"] = miss.area
    miss["fill"] = miss.area/miss.minimum_rotated_rectangle().area
    near = shapely.STRtree(g.geometry.values)
    miss["to_outline_m"] = near.query_nearest(miss.geometry.values, return_distance=True, all_matches=False)[1]
    trees = gpd.read_file(RUNS/"city2"/"trees-draft.gpkg")
    crown = rf.rasterize(trees.geometry, shape, transform=transform, dtype="uint8", default_value=1)
    miss["in_tree"] = mean(crown)
    roads = gpd.read_file(CACHE.parents[1]/"products"/CACHE.name/"road-grade"/"road-grade.gpkg")
    miss["to_road_m"] = shapely.STRtree(roads.geometry.values).query_nearest(miss.geometry.values, return_distance=True,
                                                                              all_matches=False)[1]
    city = city_limit()
    miss = miss[shapely.within(miss.representative_point().values, city)].reset_index(drop=True)
    miss["drop_m"] = drops(miss.geometry, e["height"], transform)
    in_hole = np.zeros(len(miss), bool)
    in_hole[shapely.STRtree(hole.geometry.values).query(miss.representative_point().values, "within")[0]] = True
    miss["kind"] = np.select([in_hole, miss.to_road_m < 1, (miss.ndvi > .1) | (miss.in_tree > .5), miss.to_outline_m <= 1.5],
                             ["hole in an outline", "bridge", "plants or trees", "beside an outline"], "separate")
    checked = pd.concat([g[["BLDG_ID", "BLDG_TYPE", "SOURCE", "DECISION", "DECIDED_BY", "REVIEW_FLAG", "CLASS", "AREA_M2", "geometry"]],
                         s.round(3)], axis=1)
    out = OUT/"check.gpkg"
    out.unlink(missing_ok=True)
    checked.to_file(out, layer="outlines")
    miss.to_file(out, layer="roof_outside")
    hole.to_file(out, layer="holes")
    fixes = fix_list(g, checked, hole, miss)
    summary = dict(outlines=s.verdict.value_counts().to_dict(),
                   decoys=dict(count=len(f), share={k: f[m].verdict.value_counts(normalize=True).round(3).to_dict()
                                                   for k, m in (("42 m2 and up", f.big), ("under 42 m2", ~f.big))}),
                   by_source=pd.crosstab(g.SOURCE, s.verdict).to_dict("index"),
                   by_class=pd.crosstab(g.CLASS, s.verdict).to_dict("index"),
                   by_type=pd.crosstab(g.BLDG_TYPE, s.verdict).to_dict("index"),
                   answered_by_brian=pd.crosstab(g.DECISION[g.DECIDED_BY == "Brian"], s.verdict).to_dict("index"),
                   roof_outside={k: dict(count=len(x), m2=round(x.area_m2.sum())) for k, x in miss.groupby("kind")},
                   fix_list={k: dict(count=len(x), m2=round(x.m2.sum())) for k, x in fixes.groupby("issue")},
                   holes=dict(rings=rings, unfilled={k: dict(count=len(x), outlines=x.BLDG_ID.nunique(), m2=round(x.area_m2.sum()))
                                                     for k, x in hole.groupby("holds")}))
    (HERE/"summary.json").write_text(json.dumps(summary, indent=1))
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
