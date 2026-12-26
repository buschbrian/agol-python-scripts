import unittest

import numpy as np

from reconstruct import label, pieces
from split import Params, split

P = Params(0.7, 0.3, 2.0)


def cone(x, y, top, radius, n=1500, seed=0):
    r = np.random.default_rng(seed)
    d, a = radius*np.sqrt(r.random(n)), 2*np.pi*r.random(n)
    return np.column_stack((x+d*np.cos(a), y+d*np.sin(a), top-d*1.2))


class Split(unittest.TestCase):
    def test_one_crown_stays_whole(self):
        self.assertEqual(split(cone(0, 0, 12, 4), P).max(), 0)

    def test_two_crowns_part_near_the_valley(self):
        p = np.vstack((cone(0, 0, 12, 4), cone(7, 0, 10, 4, seed=1)))
        lab = split(p, P)
        self.assertEqual(lab.max(), 1)
        # The two surfaces meet at x = 4.33; returns are split there, not by the cone they were drawn from.
        self.assertTrue((lab[p[:, 0] < 3.3] == 0).all())
        self.assertTrue((lab[p[:, 0] > 5.3] == 1).all())

    def test_taller_crowns_need_more_room(self):
        p = np.vstack((cone(0, 0, 12, 4), cone(7, 0, 10, 4, seed=1)))
        self.assertEqual(split(p, Params(0.7, 0.3, 2.0, 50, 0.3, 0.0)).max(), 1)
        self.assertEqual(split(p, Params(0.7, 0.3, 2.0, 50, 1.0, 0.0)).max(), 0)
        self.assertEqual(split(p, Params(0.7, 0.3, 2.0, 50, 0.0, 0.6)).max(), 0)

    def test_height_above_ground_parts_a_grove_on_a_slope(self):
        low, high = cone(0, 0, 10, 4), cone(8, 0, 10, 4, seed=1)
        p = np.vstack((low, high))
        self.assertEqual(split(p, P, True).max(), 1)
        steep = p.copy()
        steep[:, 2] += 1.3*p[:, 0]
        self.assertEqual(split(steep, P).max(), 0)

    def test_order_of_returns_does_not_matter(self):
        p = np.vstack((cone(0, 0, 12, 4), cone(7, 0, 10, 4, seed=1)))
        o = np.random.default_rng(3).permutation(len(p))
        np.testing.assert_array_equal(split(p, P)[o], split(p[o], P))

    def test_no_return_is_lost_and_small_pieces_join(self):
        p = np.vstack((cone(0, 0, 12, 4), cone(7, 0, 10, 1, n=20, seed=1)))
        lab = split(p, P)
        self.assertEqual((len(lab), lab.max()), (len(p), 0))

    def test_piece_belongs_to_the_tile_holding_its_top(self):
        p = np.vstack((cone(0, 0, 12, 4), cone(7, 0, 10, 4, seed=1)))
        west = pieces((p, 1, (-10, -10, 3.5, 10), P, None))
        east = pieces((p, 1, (3.5, -10, 20, 10), P, None))
        self.assertEqual((len(west), len(east)), (1, 1))

    def test_labels(self):
        self.assertEqual([label(2.9, 5, 2), label(5, 90, 11), label(5, 20, 5), label(12, 90, 11)], ["SHRUB", "BRUSH", "TREE", "TREE"])


if __name__ == "__main__":
    unittest.main()
