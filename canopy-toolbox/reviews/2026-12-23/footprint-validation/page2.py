"""Second round of the outline review: the traced pieces, a sample of the cleanup, and the cases still open.

    python -B page2.py      needs tidy.py's draft; writes cftree-runs/footprints/review2/ (outside Git)
"""
import csv
from pathlib import Path
import sys

import geopandas as gpd
import shapely

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check import HERE, OUT, OUTLINES  # noqa: E402
from page import frame, items, write  # noqa: E402
from tidy import DRAFT  # noqa: E402

FOLDER = OUT/"review2"
SAMPLE = 24


def feet(m2):
    return f"{m2*10.7639104:,.0f} sq ft"


def lost(retired, shape):
    """Joined outlines that lost more than a tenth of their area on the way: (id, the lost part, the outline they joined)."""
    for r in retired.itertuples():
        gone = r.geometry.difference(shape[r.JOINED_TO], grid_size=.001)
        if gone.area > .1*r.geometry.area:
            yield r.BLDG_ID, gone, r.JOINED_TO


def second_round(old, new, log, retired):
    rows = []
    add = lambda i, kind, name, g, piece=None, m2=None, ask=None, room=8: rows.append(
        dict(id=i, kind=kind, name=name, m2=m2, box=frame(g, room), at=g.representative_point(), piece=piece, ask=ask))
    first = {r["id"]: r for r in items(old, old.assign(REPAIR_M2=0.0))}
    shape = dict(zip(new.BLDG_ID, new.geometry))

    p = first["P01"]
    add("Q-P01", "open", f'{p["id"]}: {feet(p["m2"])} beside {p["by"]}', p["piece"], p["piece"], room=14,
        ask="You were not sure last time, so this stays out for now. Should the part inside the dashed pink line be added?")
    x = first["M2"]["at"].buffer(10)
    add("Q-M2", "open", "Structure 2, possibly a fabric building", x, room=6, ask="You were not sure last time, so it has no outline. Should it get one?")
    big = shapely.union_all(gpd.read_file(OUT/"check.gpkg", layer="holes").query("BLDG_ID == 'MB010353' and holds == 'roof'").geometry.values)
    add("Q-MB010353", "open", "MB010353: the hole in the middle", old.geometry[old.BLDG_ID == "MB010353"].iloc[0], big,
        ask="You were not sure last time, so the dashed pink part stays open. Should it be filled?")
    hand = log[log.what.str.contains("decided by hand")].drop_duplicates("BLDG_ID")
    for r in hand.itertuples():
        add(f"Q-{r.BLDG_ID}", "open", f"{r.BLDG_ID}: {feet(r.m2)}", r.geometry, r.geometry,
            ask="You decided this small outline by hand, so it was left alone. Should it join the building beside it?")

    for b, gone, to in lost(retired, shape):
        add(f"Q-{b}", "open", f"{b}: joined to {to}, but {feet(gone.area)} was trimmed", gone, gone,
            ask="The dashed pink part was cut off in the cleanup. Should it be added back to the building beside it?")

    pieces = log[log.what.str.startswith("piece added")]
    for r in pieces.sort_values("m2", ascending=False).itertuples():
        i = r.what[13:-1]
        add(f"A-{i}", "added", f"{i}: {feet(r.m2)} added to {r.BLDG_ID}", r.geometry, room=10)
    add("A-M1", "added", "Structure 1: new outline", shape["MB024859"], room=10)

    moved = log[log.what.str.startswith("strip") & (log.m2 >= 3)].drop_duplicates("BLDG_ID")
    joined = log[log.what.isin(["small outline joined", "rooftop unit joined"]) & ~log.BLDG_ID.isin([r["id"][2:] for r in rows])]
    cut = log[(log.what == "fragment cut") & (log.m2 >= 2)].drop_duplicates("BLDG_ID")
    for part, say in ((moved, "roof edge moved to the building it belongs to"), (joined, "small outline joined to the roof it sits on"),
                      (cut, "piece sticking out, trimmed")):
        for r in part.sample(SAMPLE//3, random_state=20261223).itertuples():
            add(f"C-{r.BLDG_ID}", "cleaned", f"{r.BLDG_ID}: {say}", r.geometry, r.geometry)
    assert len({r["id"] for r in rows}) == len(rows)
    return rows


def main():
    old, new = gpd.read_file(OUTLINES, layer="footprints"), gpd.read_file(DRAFT, layer="footprints")
    said = {r["id"] for r in csv.DictReader(open(HERE/"answers.csv"))}
    rows = second_round(old, new, gpd.read_file(DRAFT, layer="changes"), gpd.read_file(DRAFT, layer="retired"))
    assert not said & {r["id"] for r in rows}, "a second-round item must not reuse a first-round id"
    write(rows, old, new, FOLDER)


if __name__ == "__main__":
    main()
