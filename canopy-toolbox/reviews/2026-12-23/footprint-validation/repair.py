"""Fill the roofed holes in a new copy of the outline layer. The November layer is only read.

    python -B repair.py      writes cftree-runs/footprints/footprints-20261223-draft.gpkg

Only holes check.py read as roof, level with the building around them, are filled. A pocket of 3 m2 or more inside one that
stands under 2 m stays open. Attributes are kept and area is updated; ROOF_H50 is not, so repaired rows still carry the old one.
"""
import json
from pathlib import Path
import sys

from affine import Affine
import geopandas as gpd
import numpy as np
import rasterio.features as rf
import shapely

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check import HERE, OUT, OUTLINES  # noqa: E402

DRAFT = OUT/"footprints-20261223-draft.gpkg"


def pockets(geoms):
    """Parts of 3 m2 or more, inside the given shapes, that stand under 2 m."""
    e = np.load(OUT/"evidence.npz")
    t = Affine(.5, 0, float(e["left"]), 0, -.5, float(e["top"]))
    inside = rf.rasterize(geoms, e["height"].shape, transform=t, dtype="uint8", default_value=1)
    low = ((inside > 0) & (e["height"] < 20)).astype("uint8")
    found = [shapely.geometry.shape(p) for p, v in rf.shapes(low, mask=low > 0, transform=t)]
    return [p for p in found if p.area >= 3]


def fill(geom, pieces):
    done = shapely.union_all([geom, *pieces])
    return done if done.is_valid else shapely.make_valid(done)


def overlap(geoms):
    a, b = shapely.STRtree(geoms).query(geoms, "intersects")
    one = a < b
    return shapely.area(shapely.intersection(geoms[a[one]], geoms[b[one]])).sum()


def main():
    old = gpd.read_file(OUTLINES, layer="footprints")
    holes = gpd.read_file(OUT/"check.gpkg", layer="holes")
    holes = holes[holes.holds == "roof"]
    low = pockets(holes.geometry)
    keep_open = shapely.union_all(low)
    holes = holes.set_geometry(holes.geometry.difference(keep_open))
    new = old.copy()
    row = {b: i for i, b in enumerate(old.BLDG_ID)}
    new["REPAIR"], new["REPAIR_M2"] = "", 0.0
    for b, h in holes.groupby("BLDG_ID"):
        i = row[b]
        new.loc[i, "geometry"] = fill(old.geometry[i], h.geometry.values)
        gain = new.geometry[i].area - old.geometry[i].area
        new.loc[i, ["REPAIR", "REPAIR_M2"]] = ["roof hole filled 20261223", round(gain, 1)]
        new.loc[i, "AREA_M2"] = round(old.AREA_M2[i] + gain, 2)
        new.loc[i, "AREA_SQFT"] = round((old.AREA_M2[i] + gain)*10.7639104, 1)
    touched = new.REPAIR.ne("").values
    changed = ~shapely.equals_exact(old.geometry.values, new.geometry.values, 0)
    gain = new.area.sum() - old.area.sum()
    result = dict(outlines=len(new), repaired=int(touched.sum()), holes=len(holes), added_m2=round(float(gain), 1), pockets_left_open=len(low), pockets_m2=round(keep_open.area, 1),
                  overlap_before_m2=round(overlap(old.geometry.values), 2), overlap_after_m2=round(overlap(new.geometry.values), 2))
    assert (new.BLDG_ID == old.BLDG_ID).all() and (changed == touched).all(), "only the listed outlines may change"
    assert new.is_valid.all() and new.geom_type.isin(["Polygon", "MultiPolygon"]).all()
    assert abs(gain - holes.area.sum()) < 1, (gain, holes.area.sum())
    assert result["overlap_after_m2"] <= result["overlap_before_m2"] + .5, result
    kept = [c for c in old.columns if c not in ("geometry", "AREA_M2", "AREA_SQFT")]
    assert old[kept].equals(new[kept])
    DRAFT.unlink(missing_ok=True)
    new.to_file(DRAFT, layer="footprints")
    (HERE/"repair.json").write_text(json.dumps(result, indent=1))
    print(result)


if __name__ == "__main__":
    main()
