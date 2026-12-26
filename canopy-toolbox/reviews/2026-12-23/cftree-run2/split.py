"""Split one CFTree segment where its canopy surface has separate tops.

Surface: highest return per 0.5 m cell, gaps closed, lightly smoothed. Tops are ranked by how far the surface drops before
it meets a higher top (prominence). A top survives when that drop and its distance to the higher top are both large enough;
otherwise it joins the higher one. Deterministic, 2D: every return takes the piece of the cell it falls in.
"""
from dataclasses import dataclass

import numpy as np
from scipy import ndimage

CELL = 0.5


@dataclass(frozen=True)
class Params:
    sigma: float = 1.0        # smoothing, cells
    prominence: float = 1.5   # m
    distance: float = 3.0     # m
    min_points: int = 50
    distance_per_m: float = 0.0    # added distance for each metre of the lower top's height
    prominence_per_m: float = 0.0  # added prominence, same


def surface(p, sigma):
    ij = np.floor((p[:, :2]-p[:, :2].min(axis=0))/CELL).astype(int)+2
    shape = tuple(ij.max(axis=0)+3)
    top = np.full(shape, -np.inf)
    np.maximum.at(top, (ij[:, 0], ij[:, 1]), p[:, 2])
    seen = np.isfinite(top)
    support = ndimage.binary_closing(seen, iterations=1) | seen
    near = ndimage.distance_transform_edt(~seen, return_distances=False, return_indices=True)
    top = top[tuple(near)]
    weight = ndimage.gaussian_filter(support.astype(float), sigma)
    z0 = p[:, 2].min()
    smooth = ndimage.gaussian_filter(np.where(support, top-z0, 0.0), sigma)/np.maximum(weight, 1e-9)
    return ij, smooth, support


def split(p, params=Params(), above_ground=False):
    """Piece number for every return (0 is the piece with the highest top).

    above_ground: the third column is height above the terrain, not elevation.
    """
    ij, z, support = surface(p, params.sigma)
    cells = np.argwhere(support)
    # The surface is measured from the lowest return, which on level ground is about 2 m up.
    ground = -float(p[:, 2].min()) if above_ground else -2.0
    order = np.lexsort((cells[:, 1], cells[:, 0], -z[support]))
    cells = cells[order]
    label = np.full(z.shape, -1)
    parent, peak, count = [], [], []
    returns = np.zeros(z.shape, int)
    np.add.at(returns, (ij[:, 0], ij[:, 1]), 1)

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for i, j in cells:
        around = {find(k) for k in label[i-1:i+2, j-1:j+2].ravel() if k >= 0}
        if not around:
            parent.append(len(parent))
            peak.append((z[i, j], i, j))
            count.append(returns[i, j])
            label[i, j] = len(parent)-1
            continue
        ranked = sorted(around, key=lambda k: (-peak[k][0], k))
        best = ranked[0]
        for k in ranked[1:]:
            apart = CELL*np.hypot(peak[k][1]-peak[best][1], peak[k][2]-peak[best][2])
            tall = peak[k][0]-ground
            if peak[k][0]-z[i, j] < params.prominence+params.prominence_per_m*tall or \
                    apart < params.distance+params.distance_per_m*tall or count[k] < params.min_points:
                parent[k] = best
                count[best] += count[k]
        # The cell joins the steepest neighbour, so boundaries follow the valleys.
        block = label[i-1:i+2, j-1:j+2]
        a, b = np.nonzero(block >= 0)
        s = np.argmax(z[i-1+a, j-1+b])
        home = find(block[a[s], b[s]])
        label[i, j] = home
        count[home] += returns[i, j]
    roots = np.array([find(k) for k in range(len(parent))])
    piece = roots[label[ij[:, 0], ij[:, 1]]]
    # Pieces still too small to model join the piece whose top is nearest.
    ids, n = np.unique(piece, return_counts=True)
    large = ids[n >= params.min_points]
    if len(large) == 0:
        return np.zeros(len(p), int)
    tops = np.array([peak[k][1:] for k in large])
    for k in ids[n < params.min_points]:
        piece[piece == k] = large[np.argmin(np.hypot(*(tops-peak[k][1:]).T))]
    rank = {k: r for r, k in enumerate(sorted(large, key=lambda k: (-peak[k][0], k)))}
    return np.array([rank[k] for k in piece])
