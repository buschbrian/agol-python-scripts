"""Compare the October method and the second run on one tile, with the October 26 cues measured the same way on both."""
import json
import sys

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely

from common import OUTLINES, RUNS, TREETOPS, core


def measure(variant, tile):
    """Flags for every model in one folder of one tile, and the totals."""
    d = pd.read_parquet(RUNS/variant/tile/"models.parquet")
    rejected = int((d.state != "ok").sum())
    d = d[d.state == "ok"].reset_index(drop=True)
    hull = shapely.from_wkb(d.outline.to_numpy())
    b = core(tile)
    foot = gpd.read_file(OUTLINES, layer="footprints", bbox=(b[0]-100, b[1]-100, b[2]+100, b[3]+100)).geometry.values
    roofs = shapely.union_all(np.asarray(foot))
    shapely.prepare(roofs)
    over = shapely.area(shapely.intersection(hull, roofs))/shapely.area(hull)
    trunk = shapely.contains_xy(roofs, d.trunk_x, d.trunk_y)
    t = pd.read_csv(TREETOPS)
    t = t[t.X.between(b[0]-50, b[2]+50) & t.Y.between(b[1]-50, b[3]+50)]
    tops = shapely.points(t.X, t.Y)
    i, j = shapely.STRtree(tops).query(hull, predicate="contains")
    n = np.bincount(i, minlength=len(d))
    inside = t.X.between(b[0], b[2], inclusive="left") & t.Y.between(b[1], b[3], inclusive="left")
    covered = np.zeros(len(t), bool)
    covered[j] = True
    d["over"], d["trunk_in"], d["tops"] = over, trunk, n
    d["roof_flag"] = (over >= .25) | trunk
    d["merged_flag"] = (n >= 6) | (d.width_m > 15)

    def row(q):
        return dict(models=len(q), over_building=int(q.roof_flag.sum()), trunk_in_building=int(q.trunk_in.sum()),
                    merged_flag=int(q.merged_flag.sum()), merged_share=round(float(q.merged_flag.mean()), 4),
                    wider_15m=int((q.width_m > 15).sum()), wider_25m=int((q.width_m > 25).sum()), tops_0=int((q.tops == 0).sum()), tops_1=int((q.tops == 1).sum()),
                    tops_2_5=int(q.tops.between(2, 5).sum()), tops_6_up=int((q.tops >= 6).sum()),
                    median_height_m=round(float(q.height_m.median()), 1), median_width_m=round(float(q.width_m.median()), 1))
    tall = (t.HEIGHT_M >= 5) & inside
    over_roof = shapely.contains_xy(roofs, t.X, t.Y)
    return d, dict(rejected=rejected, points=int(d.points.sum()), outline_ha=round(shapely.union_all(hull).area/1e4, 2),
                   treetops_5m_covered=round(float(covered[tall].mean()), 4), treetops_outside_buildings_covered=round(float(covered[tall & ~over_roof].mean()), 4),
                   treetops_over_buildings_covered=round(float(covered[tall & over_roof].mean()), 4),
                   labels=d.label.value_counts().to_dict(),
                   all=row(d), trees=row(d[d.label == "TREE"]))


if __name__ == "__main__":
    tile, second = sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "masked-split"
    old, a = measure("october", tile)
    new, b = measure(second, tile)
    m, r = b["all"], a["all"]
    rules = dict(trunk_drop=round(1-m["trunk_in_building"]/r["trunk_in_building"], 3),
                 treetops_outside_change=round(b["treetops_outside_buildings_covered"]-a["treetops_outside_buildings_covered"], 4),
                 treetops_change=round(b["treetops_5m_covered"]-a["treetops_5m_covered"], 4), roof_drop=round(1-m["over_building"]/r["over_building"], 3), merged_share_drop=round(1-m["merged_share"]/r["merged_share"], 3),
                 closed_share=round(m["models"]/(m["models"]+b["rejected"]), 4))
    out = dict(tile=tile, october=a, second=b, rules=rules)
    (RUNS/f"compare-{tile}.json").write_text(json.dumps(out, indent=1)+"\n")
    print(json.dumps(out, indent=1))
