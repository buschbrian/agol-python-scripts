"""Second draft of the outlines: Brian's answers applied and the small fragments cleaned up. The November layer is only read.

    python -B tidy.py      needs check.gpkg, planes.gpkg and answers.csv
                           writes cftree-runs/footprints/footprints-20261223-draft2.gpkg (footprints, retired, changes)

A fragment is a part of an outline under 1.2 m wide, a whole outline that thin, or a loose part under 5 m2. One that lies along
a neighbour and on that neighbour's LoD2.2 roof plane joins the neighbour. Others under 10 m2 are cut off. Outlines
under 20 m2 on the roof plane of a larger one join it, and so do rooftop units under 60 m2 that a large roof surrounds. Specks under 4 m2 and slits under 1 m inside an outline are closed.
"""
from collections import defaultdict
import csv
import json
from pathlib import Path
import sys

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
import rasterio.features as rf
import shapely
from affine import Affine
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check import HERE, OUT, OUTLINES, TERRAIN  # noqa: E402
from page import items  # noqa: E402
from repair import overlap  # noqa: E402

DRAFT = OUT/"footprints-20261223-draft2.gpkg"
THIN, SLIT = .6, .5             # half widths, metres
CUT, LOOSE, SMALL, SPECK, UNIT = 10, 5, 20, 4, 60      # square metres
ON_PLANE = .4                   # metres off a roof plane
STEP = 1                        # a small outline this much lower than the roof beside it, metres, is its own building
CONTACT = .3                    # share of a fragment's edge that must lie along its new owner


def grow(g, r):
    out = np.atleast_1d(shapely.buffer(g, r, join_style="mitre", mitre_limit=5))
    for i in np.flatnonzero(~shapely.is_valid(out)):       # sharp corners can come out crossed
        out[i] = shapely.MultiPolygon(polygons(out[i])).buffer(0)
    return out if np.ndim(g) else out[0]


def polygons(g):
    g = g if g.is_valid else shapely.make_valid(g)
    return [p for q in shapely.get_parts(g) for p in shapely.get_parts(q) if p.geom_type == "Polygon" and p.area > 1e-4]


def merge(shapes):
    parts = polygons(shapely.union_all(shapes, grid_size=.001))
    return shapely.MultiPolygon(parts) if len(parts) > 1 else parts[0] if parts else shapely.Polygon()


def minus(a, b):
    return merge([a.difference(b, grid_size=.001)])


class Roofs:
    """Heights from the first returns and the November roof planes, to tell whose roof a fragment lies on."""

    def __init__(self):
        e = np.load(OUT/"evidence.npz")
        self.height, self.left, self.top = e["height"], float(e["left"]), float(e["top"])
        with rasterio.open(TERRAIN) as src:
            self.ground = src.read(1)
        assert self.ground.shape == self.height.shape
        self.faces = {b: f for b, f in gpd.read_file(OUT/"planes.gpkg").groupby("BLDG_ID")}

    def cells(self, g):
        """x, y, elevation and height above ground of the measured cells in a shape."""
        x0, y0, x1, y1 = g.bounds
        c0, r0 = int((x0 - self.left)*2), int((self.top - y1)*2)
        c1, r1 = int((x1 - self.left)*2) + 1, int((self.top - y0)*2) + 1
        at = Affine(.5, 0, self.left + c0/2, 0, -.5, self.top - r0/2)
        inside = rf.rasterize([g], (r1 - r0, c1 - c0), transform=at, all_touched=g.area < 4).astype(bool)
        h = self.height[r0:r1, c0:c1]
        r, c = np.nonzero(inside & (h < 255))
        h = h[r, c]/10
        return at.c + c/2 + .25, at.f - r/2 - .25, self.ground[r0 + r, c0 + c] + h, h

    def off(self, g, owner):
        """Median distance between the surface in g and the owner's nearest roof plane; nan when it cannot be told."""
        x, y, z, h = self.cells(g)
        up = h >= 1.5
        if up.sum() < 2 or owner not in self.faces:
            return np.nan
        f = self.faces[owner]
        f = f[f.distance(g).values < 1.5]
        if f.empty:
            return np.nan
        x, y, z = x[up], y[up], z[up]
        k = shapely.distance(shapely.points(x, y)[:, None], np.array(f.geometry.values)[None]).argmin(1)     # each cell against its nearest face
        q = {c: f[c].values[k] for c in ("a", "b", "c", "x0", "y0")}
        return np.median(np.abs(z - (q["a"]*(x - q["x0"]) + q["b"]*(y - q["y0"]) + q["c"])))

    def below(self, g, roof):
        """How many metres lower g stands than the roof within 2 m of it."""
        side = minus(merge([roof.intersection(g.buffer(2), grid_size=.001)]), g)
        a, b = self.cells(g)[3], self.cells(side)[3] if side.area > 1 else np.empty(0)
        a, b = a[a >= 1.5], b[b >= 1.5]
        return np.median(b) - np.median(a) if len(a) and len(b) else 0

    def standing(self, g):
        h = self.cells(g)[3]
        return (h >= 1.5).mean() if len(h) else 0


    def trace(self, piece, reach):
        """The whole level roof around a piece, out to `reach` metres, with rooftop units filled in."""
        x0, y0, x1, y1 = piece.buffer(reach + 2).bounds
        c0, r0 = int((x0 - self.left)*2), int((self.top - y1)*2)
        h = self.height[r0:int((self.top - y0)*2) + 1, c0:int((x1 - self.left)*2) + 1]
        at = Affine(.5, 0, self.left + c0/2, 0, -.5, self.top - r0/2)
        seed = rf.rasterize([piece], h.shape, transform=at).astype(bool)
        level = np.median(h[seed & (h < 255)])
        near = rf.rasterize([piece.buffer(reach)], h.shape, transform=at).astype(bool)
        roof = near & (h < 255) & (h >= 20) & (np.abs(h.astype(int) - level) <= 15) | seed
        roof = ndimage.binary_fill_holes(ndimage.binary_closing(roof, np.ones((3, 3))))
        roof = ndimage.binary_opening(roof, np.ones((3, 3))) | seed
        lab, _ = ndimage.label(roof)
        keep = np.isin(lab, np.unique(lab[seed]))
        return merge([shapely.geometry.shape(p) for p, v in rf.shapes(keep.astype("uint8"), mask=keep, transform=at)])


def straighten(piece, angle):
    """Square corners where they fit; plain straight edges where the roof is slanted."""
    square, plain = square_up(piece, angle), merge([piece.simplify(.8)])
    return square if shapely.get_num_coordinates(square) <= shapely.get_num_coordinates(plain) + 4 else plain


def square_up(piece, angle, least=1.0):
    """A cell-edged piece redrawn with straight edges along the given angle; steps shorter than `least` are levelled out."""
    mid = piece.centroid
    turned = shapely.affinity.rotate(piece, -angle, origin=mid)
    x0, y0, x1, y1 = turned.buffer(3).bounds
    size = .25
    at = Affine(size, 0, x0, 0, -size, y1)
    grid = rf.rasterize([turned], (int((y1 - y0)/size) + 1, int((x1 - x0)/size) + 1), transform=at)
    shape = shapely.union_all([shapely.geometry.shape(p) for p, v in rf.shapes(grid, mask=grid > 0, transform=at)])
    shape = grow(grow(grow(grow(shape, .75), -1.5), 1.5), -.75)
    out = []
    for p in polygons(shape):
        ring = np.array(shapely.Polygon(p.exterior).simplify(0).exterior.coords)[:-1]
        if ring[0][1] != ring[1][1]:
            ring = np.roll(ring, -1, axis=0)
        line = [ring[i][1] if i % 2 == 0 else ring[i][0] for i in range(len(ring))]     # each edge by its fixed coordinate
        while len(line) > 4:
            n = len(line)
            size_of = [abs(line[(i + 1) % n] - line[i - 1]) for i in range(n)]
            i = int(np.argmin(size_of))
            if size_of[i] >= least:
                break
            a, b, wa, wb = (i - 1) % n, (i + 1) % n, size_of[i - 1], size_of[(i + 1) % n]
            line[a] = (line[a]*wa + line[b]*wb)/max(wa + wb, 1e-9)
            line = [v for k, v in enumerate(line) if k not in (i, b)]
            if b == 0:      # keep the horizontal edges on even places
                line = line[1:] + line[:1]
        n = len(line)
        pts = [(line[(i + 1) % n], line[i]) if i % 2 == 0 else (line[i], line[(i + 1) % n]) for i in range(n)]
        out += polygons(shapely.Polygon(pts))
    return shapely.affinity.rotate(shapely.union_all(out), angle, origin=mid)


def heading(g):
    """Direction of most of an outline's edge length, degrees, 0 to 90."""
    p = np.array(max(shapely.get_parts(g), key=lambda q: q.area).exterior.coords)
    d = np.diff(p, axis=0)
    length = np.hypot(*d.T)
    a = np.degrees(np.arctan2(d[:, 1], d[:, 0])) % 90
    turn = np.abs((a[:, None] - a + 45) % 90 - 45)
    return a[np.argmax((length*(turn < 3)).sum(1))]


class Layer:
    def __init__(self, g):
        self.g, self.ids = list(g.geometry.values), g.BLDG_ID.values
        self.row = {b: i for i, b in enumerate(self.ids)}
        self.log, self.gone = [], {}

    def note(self, what, i, m2, shape, to=""):
        self.log.append(dict(what=what, BLDG_ID=self.ids[i], to_id=to, m2=round(m2, 2), geometry=shape))

    def near(self, g, i, reach=.3):
        return [j for j in self.tree.query(g, predicate="dwithin", distance=reach) if j != i and j not in self.gone]

    def index(self):
        self.tree = shapely.STRtree(np.array(self.g))

    def clear(self, g, i):
        """g without the parts other outlines already cover."""
        others = [self.g[j] for j in self.near(g, i, 0)]
        return minus(g, shapely.union_all(others)) if others else g


def contact(f, g):
    return f.boundary.intersection(g.buffer(.15)).length


def best_owner(lay, roofs, f, i, limit=ON_PLANE):
    """The neighbour whose edge a fragment follows and whose roof plane it is on."""
    found = []
    for j in lay.near(f, i):
        share = contact(f, lay.g[j])/f.length
        if share >= CONTACT and lay.g[j].area > f.area:
            off = roofs.off(f, lay.ids[j])
            if off <= limit:
                found.append((share, j, off))
    return max(found, default=None)


def answers(lay, g, holes, said, roofs):
    """Fill the roofed holes and add the pieces, except where Brian said otherwise."""
    for b, h in holes[holes.holds == "roof"].groupby("BLDG_ID"):
        i = lay.row[b]
        if said.get(b, "Looks right") == "Looks right":
            lay.g[i] = merge([lay.g[i], *h.geometry.values])
            lay.note("roofed hole filled", i, h.area.sum(), h.union_all())
    lay.index()
    for r in items(g, g.assign(REPAIR_M2=0.0)):
        if r["kind"] != "possible" or said[r["id"]] != "Roof, add it":
            continue
        i = lay.row[r["by"]]
        new = straighten(roofs.trace(r["piece"], 2.5), heading(lay.g[i]))
        both = merge([lay.g[i], new])
        joined = merge([both, *[p for p in polygons(minus(grow(grow(both, .9), -.9), both)) if p.distance(new) < .1]])
        inner = [shapely.Polygon(q) for p in polygons(joined) for q in p.interiors]
        joined = merge([joined, *[q for q in inner if q.area < UNIT and q.distance(new) < .1 and roofs.standing(q) >= .7]])
        added = merge([p for p in polygons(lay.clear(minus(joined, lay.g[i]), i)) if p.area >= 1])
        lay.g[i] = merge([lay.g[i], added])
        lay.note(f"piece added ({r['id']})", i, added.area, added)
        lay.index()


def fragments(lay, roofs, held):
    opened = grow(grow(np.array(lay.g), -THIN), THIN + .02)
    give = defaultdict(list)
    for i, (g, o) in enumerate(zip(lay.g, opened)):
        if i in lay.gone:
            continue
        thin = [p for p in polygons(minus(g, o)) if p.area >= .3]
        core = minus(g, shapely.union_all(thin)) if thin else g
        parts = polygons(core)
        loose = [p for p in parts if p.area < LOOSE] if (len(polygons(g)) > 1 or thin) else []
        whole = len(loose) == len(parts)
        if whole and polygons(core):       # nothing solid is left: judge the outline as one piece
            thin, loose = [g], []
        whole = whole or not parts
        if whole and held[i]:
            lay.note("left, thin outline decided by hand", i, g.area, g)
            continue
        gave, dropped = [], []
        for f in thin + loose:
            to = best_owner(lay, roofs, f, i)
            if whole and to and f.area >= 5 and roofs.below(f, lay.g[to[1]]) > STEP:
                to = None
            own = 0 if whole else contact(f, shapely.union_all([p for p in parts if p.area >= LOOSE]))/f.length
            if to and to[0] > own:
                give[to[1]].append((i, f))
                gave.append((f.area, to[1]))
                lay.g[i] = minus(lay.g[i], f)
                lay.note("strip moved to neighbour", i, f.area, f, lay.ids[to[1]])
            elif whole:
                if f.equals(g) or f is thin[0]:
                    lay.note("left, thin outline with no owner", i, g.area, g)
            elif f.area >= CUT:
                lay.note("left, over 10 m2", i, f.area, f)
            elif len(polygons(minus(lay.g[i], f))) > len(polygons(lay.g[i])) and roofs.standing(f) >= .5:
                lay.note("left, roofed link", i, f.area, f)
            else:
                lay.g[i] = minus(lay.g[i], f)
                dropped.append(f)
        j = max(gave)[1] if gave else None
        if gave and lay.g[i].area < LOOSE:       # hardly anything is left: the rest goes along
            dropped += polygons(lay.g[i])
            lay.g[i] = shapely.Polygon()
        gone = lay.g[i].is_empty
        for f in dropped:
            if gone and j is not None and f.distance(lay.g[j]) < 1.5:
                give[j].append((i, f))
                lay.note("strip moved to neighbour", i, f.area, f, lay.ids[j])
            else:
                lay.note("fragment cut", i, f.area, f)
    settle(lay, give)


def settle(lay, give):
    for j, got in give.items():
        whole = merge([lay.g[j], *[grow(f, .02) for _, f in got]])
        seam = minus(grow(grow(whole, .2), -.2), whole)       # a hairline gap would leave the strip loose
        lay.g[j] = whole if seam.is_empty else merge([whole, grow(lay.clear(seam, j), .005)])
    for i, g in enumerate(lay.g):
        if i not in lay.gone and g.area < 1:
            to = [r["to_id"] for r in lay.log if r["BLDG_ID"] == lay.ids[i] and r["to_id"]]
            lay.gone[i] = to[-1] if to else ""
    lay.index()


def solid(g):
    """An outline without its strips, so that a strip wrapped around a building does not count as the roof beside it."""
    return grow(grow(g, -THIN), THIN)


def enclosing(lay, p, i):
    """The large outline that surrounds a small one, as a roof surrounds the units standing on it."""
    for j in lay.near(p, i, 1):
        if lay.g[j].area >= max(400, 10*p.area) and p.boundary.intersection(solid(lay.g[j]).buffer(1)).length >= .8*p.length:
            return 1, j, 0


def small(lay, roofs, held):
    give = defaultdict(list)
    for i in np.argsort([p.area for p in lay.g]):
        p = lay.g[i]
        if i in lay.gone or p.area >= UNIT:
            continue
        around = enclosing(lay, p, i) if roofs.standing(p) >= .5 else None
        to = around or (best_owner(lay, roofs, p, i, .3) if p.area < SMALL else None)
        if to and not around and contact(p, solid(lay.g[to[1]]).buffer(.15)) < CONTACT*p.length:
            continue
        if to and roofs.below(p, lay.g[to[1]]) > STEP:
            lay.note("left, stands lower than its neighbour", i, p.area, p, lay.ids[to[1]])
            continue
        if not to or lay.g[to[1]].area < 3*p.area:
            continue
        if held[i]:
            lay.note("left, small outline decided by hand", i, p.area, p, lay.ids[to[1]])
            continue
        give[to[1]].append((i, p))
        lay.note("rooftop unit joined" if around else "small outline joined", i, p.area, p, lay.ids[to[1]])
        lay.g[i] = shapely.Polygon()
    settle(lay, give)


def close(lay, skip):
    """Fill specks and slits, never over another outline."""
    slits = grow(grow(np.array(lay.g), SLIT), -SLIT)
    for i, g in enumerate(lay.g):
        if i in lay.gone or lay.ids[i] in skip:
            continue
        specks = [shapely.Polygon(r) for q in shapely.get_parts(g) for r in q.interiors]
        bits = [("speck closed", p) for p in specks if p.area < SPECK]
        bits += [("slit closed", p) for p in polygons(minus(slits[i], g)) if .1 <= p.area < CUT]
        done = g
        for what, p in bits:
            p = minus(p, done)
            p = lay.clear(p, i) if p.area > .001 else p
            if p.area > .02:
                done = merge([done, grow(p, .005)])
                lay.note(what, i, p.area, p)
        lay.g[i] = done
    lay.index()


def finish(lay, old):
    """Trim slivers of overlap made by joining, and drop points that no longer turn a corner."""
    for i, g in enumerate(lay.g):
        if i in lay.gone or g.equals_exact(old[i], 0):
            continue
        g = merge([g.simplify(.03)])
        before = [j for j in lay.near(g, i, 0)]
        for j in before:
            extra = g.intersection(lay.g[j])
            if extra.area > 1e-4 and extra.area > old[i].intersection(old[j]).area + 1e-4:
                g = minus(g, lay.g[j])
        lay.g[i] = merge([p for p in polygons(g) if p.area >= .5])
        lay.index()


def main():
    old = gpd.read_file(OUTLINES, layer="footprints")
    said = {r["id"]: r["answer"] for r in csv.DictReader(open(HERE/"answers.csv"))}
    holes = gpd.read_file(OUT/"check.gpkg", layer="holes")
    lay, roofs = Layer(old), Roofs()
    answers(lay, old, holes, said, roofs)
    held = (old.DECIDED_BY == "Brian").values | (old.BLDG_TYPE == "shed").values
    leave = {b for b, a in said.items() if b.startswith("MB") and a != "Looks right"}
    for _ in range(2):
        lay.log = [r for r in lay.log if not r["what"].startswith("left")]
        fragments(lay, roofs, held)
        small(lay, roofs, held)
        close(lay, leave)
    finish(lay, old.geometry.values)

    log = gpd.GeoDataFrame(lay.log, crs=old.crs)
    new = old.copy()
    new["geometry"] = gpd.GeoSeries(lay.g, crs=old.crs)
    changed = np.array([not a.equals_exact(b, 0) for a, b in zip(old.geometry, new.geometry)])
    real = log[~log.what.str.startswith("left")]
    notes = pd.concat([real[["BLDG_ID", "what"]], real[real.to_id != ""][["to_id"]].rename(columns=dict(to_id="BLDG_ID")).assign(
        what="gained from neighbour")]).drop_duplicates().groupby("BLDG_ID").what.agg("; ".join)
    new["CHANGE"] = np.where(changed, new.BLDG_ID.map(notes).fillna("overlap trimmed"), "")
    new["CHANGE_M2"] = np.where(changed, (new.area - old.area).round(2), 0.0)
    new.loc[changed, "AREA_M2"] = new.area[changed].round(2)
    new.loc[changed, "AREA_SQFT"] = (new.area[changed]*10.7639104).round(1)
    blocks = lambda g: sum(p.area >= 10 for p in polygons(g))
    for i, (a, b) in enumerate(zip(old.geometry, new.geometry)):
        if changed[i] and i not in lay.gone and blocks(b) > max(blocks(a), 1):
            log.loc[len(log)] = dict(what="left, now separate blocks", BLDG_ID=lay.ids[i], to_id="", m2=round(b.area, 2), geometry=b)
    retired = old[old.index.isin(lay.gone)].copy()
    retired["JOINED_TO"] = [lay.gone[i] for i in retired.index]
    new = new[~new.index.isin(lay.gone)]
    m1 = next(r for r in items(old, old.assign(REPAIR_M2=0.0)) if r["id"] == "M1")
    new = add_missing(new, m1, roofs)
    new["ROOF_H50_NEW"] = np.nan
    for i in new.index[new.CHANGE != ""]:
        h = roofs.cells(new.geometry[i])[3]
        new.loc[i, "ROOF_H50_NEW"] = round(float(np.median(h[h >= 1.5])), 2) if (h >= 1.5).any() else np.nan
    assert new.is_valid.all() and (new.area > 0).all() and new.BLDG_ID.is_unique
    was, now = overlap(old.geometry.values), overlap(new.geometry.values)
    result = dict(november=len(old), outlines=len(new), changed=int((new.CHANGE != "").sum()), retired=len(retired),
                  area_before_m2=round(old.area.sum()), area_after_m2=round(new.area.sum()), overlap_before_m2=round(was, 2), overlap_after_m2=round(now, 2),
                  steps={k: dict(count=len(x), outlines=x.BLDG_ID.nunique(), m2=round(x.m2.sum(), 1))
                         for k, x in log.groupby(log.what.str.replace(r" \(P\d+\)", "", regex=True))})
    print(json.dumps(result, indent=1))
    assert now <= was + 1, "joining made outlines overlap"
    DRAFT.unlink(missing_ok=True)
    new.to_file(DRAFT, layer="footprints")
    retired.to_file(DRAFT, layer="retired")
    log.to_file(DRAFT, layer="changes")
    (HERE/"tidy.json").write_text(json.dumps(result, indent=1))


def add_missing(new, m1, roofs):
    x0, y0, x1, y1 = m1["box"]
    side = gpd.read_file(OUT/"check.gpkg", layer="roof_outside")
    p = side.geometry[side.distance(m1["at"]).idxmin()]
    p = roofs.trace(p, 20)
    rect = np.array(p.minimum_rotated_rectangle.exterior.coords)
    d = rect[1] - rect[0]
    shape = merge([straighten(p, np.degrees(np.arctan2(d[1], d[0])) % 90)])
    row = {c: None for c in new.columns}
    row.update(BLDG_ID=f"MB{int(new.BLDG_ID.str[2:].max()) + 1:06d}", BLDG_TYPE="building", SOURCE="LIDAR", DECISION="ADD_OUTLINE", DECIDED_BY="Brian",
               AREA_M2=round(shape.area, 2), AREA_SQFT=round(shape.area*10.7639104, 1), CHANGE="outline added (M1)", CHANGE_M2=round(shape.area, 2),
               geometry=shape)
    both = pd.concat([new, gpd.GeoDataFrame([row], crs=new.crs)], ignore_index=True)
    for c in new.columns.drop("geometry"):
        both[c] = both[c].astype(new[c].dtype)       # an empty cell must not turn a number column into text
    return both


if __name__ == "__main__":
    main()
