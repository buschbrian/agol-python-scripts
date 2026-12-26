# Second CFTree run: one-tile test on 12TVL2804 (December 23, 2026)

Later rounds: [round two](ROUND2.md) on 12TVL2805, [round three](ROUND3.md) on 12TVL3205 and
[round four](ROUND4.md) on steep ground.

**Every count here is an unvalidated planning estimate from 2023 LiDAR, for one test tile at a time.** None is a field count, and
none should be scaled up to a city or street total. These files were copied together from a local working branch, so this
history does not show the order in which the rules and results were written. Some related local drafts are not included.

Tests the plan in [model-review](../../2026-10-26/model-review/README.md) on one tile, on the Mac, before any citywide run.
Everything is a local draft and an unvalidated planning estimate.

## Rules fixed before any second-run result was seen

Changes from October: vegetation inside the November 10 building outlines is removed before segmentation; CFTree's own
segments are then split where their canopy surface has separate tops; pieces under 3 m, and low wide masses (under 6 m, at
least 40 m2, less than half as tall as wide), are labelled shrub or brush instead of tree.

Split settings are chosen on half of Brian's MERGED and ONE_TREE answers that fall on local tiles and scored on the other
half. The half is set by the first hex digit of the model id (even: calibrate). Tile 12TVL3302 is an evaluation holdout and
is not used. A tree counts as split when no piece holds 85% of its returns.

The tile is clearly better, and a citywide run is worth proposing, only if all of these hold:

1. Held-out answers: at least 60% of MERGED are split and at least 80% of ONE_TREE stay whole.
2. Models over buildings (a quarter of the outline over one, or the trunk inside one) fall by at least 80%.
3. Models with six or more October 22 treetops inside, or wider than 15 m, fall by at least half as a share of models.
4. At least 99% of the reconstructed trees are closed, finite models.

## Result: better, but it does not pass

| Rule | Needed | Result | |
|---|---|---|---|
| Held-out MERGED split | 60% | 5 of 8 (63%) | pass |
| Held-out ONE_TREE whole | 80% | 9 of 11 (82%) | pass |
| Models over buildings | down 80% | 269 to 56, down 79.2% | **miss** |
| Merged cue, share of models | down half | 24.0% to 4.4%, down 82% | pass |
| Closed, finite models | 99% | 6,054 of 6,054 | pass |

The miss is three models (53 would pass). The threshold was not moved and nothing was retuned on this tile.

**The larger concern is over-splitting.** Counting both halves, 3 of the 7 reviewed single trees with crowns wider than 10 m
are broken up, against 0 of the 12 narrower ones. Models with no October 22 treetop inside rose from 71 to 530, and 439
of those come from split segments. The held-out samples are small, so the first two passes are weak evidence.
The chosen settings are also the lowest value tried for all three parameters, the end that splits most.

**The answers test the splitter, not the whole second run.** The reviewed trees are October's segments, rebuilt without the
building mask and then split. The second run masks buildings and segments again first, so its segments can differ.

**Some canopy is no longer covered.** Masking drops branches over roofs, and splitting tightens the outlines; the two
effects were not measured separately. The area inside the outlines falls from 27.65 to 24.41 ha, and treetops of 5 m and up inside an outline fall from 93.9% to 90.9%.

| | October method | Second run |
|---|---:|---:|
| Models | 3,201 | 6,054 |
| Tree / shrub / brush | 3,094 / 87 / 20 | 5,906 / 135 / 13 |
| Wider than 15 m | 497 | 104 |
| Six or more treetops inside | 633 | 197 |
| One treetop inside | 871 | 2,779 |

![Before and after](evidence/before-after.png)

## How close the Mac's baseline is to October

The unchanged method gives 3,201 models here and 3,186 in October. The inputs differ slightly: this run reads the
October 22 combined classes, and October read the refined LAS. Ids are hashes of the highest return, so 78 of Brian's
reviewed trees on local tiles were re-created with their original ids. 12TVL2903 is not one of the 61 survey
tiles, so both methods have no margin at that corner.

## Time and memory (M6, 32 GB, desktop apps open)

Segmentation of the tile took 6 to 7 minutes and up to 7.6 GB. Splitting and modelling took under a minute with five workers.
Memory per tile, not cores, sets how many tiles can run at once: two is safe, three needs the desktop apps closed.

## Reproduce

Needs the scene cache in `millcreek-lidar-scenes/data` and tiles 12TVL2904 and 12TVL2905 in `cftree-runs/tiles` (from
the city's lidar library). Python packages: numpy, scipy, laspy[lazrs], rasterio, shapely, geopandas, pandas, pyarrow,
trimesh 5.2.0, matplotlib. `calibrate.py` only prints the grid: copy
`evidence/settings.json` to `cftree-runs/` before `--score` or `reconstruct.py --split`.

```
python -B find_answers.py && python -B crops.py && python -B calibrate.py        (calibration half)
python -B calibrate.py --score                                                    (held-out half)
python -B segment.py 12TVL2804 october && python -B segment.py 12TVL2804 masked
python -B reconstruct.py 12TVL2804 october && python -B reconstruct.py 12TVL2804 masked --split
python -B compare.py 12TVL2804 && python -B look.py 12TVL2804 evidence/before-after.png
python -B -m unittest test_split
```
