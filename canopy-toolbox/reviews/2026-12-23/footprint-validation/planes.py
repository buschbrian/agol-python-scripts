"""Read every LoD2.2 roof face of the November roofer model, with its plane, into cftree-runs/footprints/planes.gpkg.

    python -B planes.py      z = a*(x - x0) + b*(y - y0) + c, metres, EPSG:6341 and the model's own heights
"""
import json
from pathlib import Path
import sys

import geopandas as gpd
import numpy as np
import shapely

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check import CACHE, OUT  # noqa: E402


def newell(p):
    q = np.roll(p, -1, axis=0)
    return np.array([((p[:, 1] - q[:, 1])*(p[:, 2] + q[:, 2])).sum(), ((p[:, 2] - q[:, 2])*(p[:, 0] + q[:, 0])).sum(),
                     ((p[:, 0] - q[:, 0])*(p[:, 1] + q[:, 1])).sum()])


def main():
    model = json.loads((CACHE/"roofer.city.json").read_text())
    at = np.array(model["vertices"])*model["transform"]["scale"] + model["transform"]["translate"]
    objects, rows = model["CityObjects"], []
    for o in objects.values():
        if o["type"] != "BuildingPart":
            continue
        owner, solid = objects[o["parents"][0]]["attributes"], o["geometry"][0]
        kinds = solid["semantics"]["surfaces"]
        for face, v in zip(solid["boundaries"][0], solid["semantics"]["values"][0]):
            if v is None or kinds[v]["type"] != "RoofSurface":
                continue
            ring = at[face[0]]
            mid = ring.mean(0)
            nx, ny, nz = newell(ring - mid)
            if abs(nz) < 1e-6:
                continue
            shape = shapely.Polygon(ring[:, :2], [at[h][:, :2] for h in face[1:]]).buffer(0)
            rows.append((owner["BLDG_ID"], kinds[v]["rf_slope"], -nx/nz, -ny/nz, *mid, shape.area, shape))
    faces = gpd.GeoDataFrame(rows, columns=["BLDG_ID", "slope", "a", "b", "x0", "y0", "c", "m2", "geometry"], crs=6341)
    (OUT/"planes.gpkg").unlink(missing_ok=True)
    faces.to_file(OUT/"planes.gpkg", layer="planes")
    print(len(faces), "faces on", faces.BLDG_ID.nunique(), "outlines")


if __name__ == "__main__":
    main()
