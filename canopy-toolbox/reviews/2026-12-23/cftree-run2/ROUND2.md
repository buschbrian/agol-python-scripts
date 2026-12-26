# Second round: tile 12TVL2805

Follows the [first round](README.md), which over-split wide crowns and dropped branches over roofs. Local drafts, unvalidated
planning estimates.

## Rules fixed before any second-round result was seen

Changes: vegetation inside a building outline is kept when it is well above the roof returns beneath it; a crown top must
stand further from its neighbour, and drop further between them, the taller the tree.

Answers are now graded on the whole method: buildings masked, CFTree run again, crowns split. A reviewed tree is split when
no final piece holds 85% of the returns of the model Brian saw that survive the mask.

- Settings are chosen on the MERGED and ONE_TREE answers from the 17 tiles used in round one (both halves, already seen).
- They are graded once on answers from the other survey tiles, which no setting has touched. The evaluation tiles 12TVL3302
  and 12TVL2203 are left out of both.

A citywide run is worth proposing only if all of these hold:

1. Fresh answers: at least 60% of MERGED split and at least 80% of ONE_TREE whole.
2. Fresh ONE_TREE answers with October crowns wider than 10 m: at least 70% whole.
3. On 12TVL2805, models with the inferred trunk inside a building fall by at least 80%.
4. On 12TVL2805, the merged cue falls by at least half as a share of models.
5. On 12TVL2805, treetops of 5 m and up inside an outline fall by no more than 1 percentage point.
6. At least 99% of the reconstructed trees are closed, finite models.

A ONE_TREE answer that loses more than half its returns to the mask counts as not whole, and a MERGED one as not split.
(This sentence was added when the settings were locked, before the fresh answers were graded.)

The October building cue (a quarter of the outline over a building) is reported but is not a rule here, because branches
kept above roofs raise it by design.

## Result: does not pass

| Rule | Needed | Result | |
|---|---|---|---|
| 1. Fresh MERGED split | 60% | 15 of 27 (56%) | **miss** |
| 1. Fresh ONE_TREE whole | 80% | 44 of 46 (96%) | pass |
| 2. Fresh wide ONE_TREE whole | 70% | 4 of 5 (80%) | pass, very few trees |
| 3. Trunks inside buildings | down 80% | 84 to 92, up 9.5% | **miss** |
| 4. Merged cue, share of models | down half | 24.2% to 6.8%, down 72% | pass |
| 5. Treetops 5 m and up covered | down 1 point at most | 94.7% to 93.2%, down 1.4 | **miss** |
| 6. Closed, finite models | 99% | 6,571 of 6,577 | pass |

- **Splitting is safer.** Single trees nearly always stay whole. About four in ten merged trees still are not split. None of
  the 432 settings tried did better on the seen answers without breaking more single trees. The misses were not examined.
- **Keeping branches over roofs probably caused the building miss.** The 92 models with a trunk in a building have a
  median of 67% of their returns over one, and 74 come from split segments. A run on this tile with everything over
  buildings removed, which would isolate the cause, was not done. The October building cue went from 262 to 274. Round one removed
  everything inside the outlines and cut trunks in buildings from 85 to 14, but on
  12TVL2804 and with other split settings.
- Of the treetops of 5 m and up, 160 lost cover (104 over buildings, 56 not) and 20 gained it.
- Models rose from 3,859 to 6,571; those with no October 22 treetop inside rose from 125 to 501.

Settings were locked in a local commit, not in this history, before the fresh answers were graded, and graded once. On the seen answers they
split 11 of 19 MERGED and kept 19 of 22 ONE_TREE whole, tied with many other settings. Width here is the equivalent
circle of the crown's hull; round one used the longer side of its bounding box, so the "wide" groups are not the same.

![Before and after](evidence/before-after-2805.png)

## Time and memory

Two segmentations of the tile ran together in 8 minutes, each under 4.5 GB. Modelling took 72 seconds.

## Reproduce

Needs all 61 survey tiles except 12TVL2203 (the scene cache or `cftree-runs/tiles`), their names in `cftree-runs/survey.txt`,
one empty file per round-one tile in `cftree-runs/round1-tiles/`, and `evidence/settings2.json` copied to `cftree-runs/`.

```
python -B crops2.py seen && python -B calibrate2.py
python -B crops2.py fresh && python -B calibrate2.py --score
python -B segment.py 12TVL2805 october && python -B segment.py 12TVL2805 roofed
python -B reconstruct.py 12TVL2805 october && python -B reconstruct.py 12TVL2805 roofed --split --settings settings2.json
python -B compare.py 12TVL2805 roofed-split && python -B look.py 12TVL2805 evidence/before-after-2805.png roofed-split
```
