# Third round: the combined method on tile 12TVL3205

Brian chose this on December 23 after [round two](ROUND2.md) failed: remove everything inside the building outlines before
segmentation (round one) and split with round two's locked settings (`evidence/settings2.json`, unchanged). The results are
to be called "trees or tree groups". Local drafts, unvalidated planning estimates.

## Rules fixed before any third-round result was seen

He accepts losing some canopy over roofs, and leaving roughly four in ten merged trees unsplit. The rules follow from that,
so three are looser than before: MERGED (was 60%), the building cue (was 80%; round one reached 79.2%), and treetop cover,
which now counts only treetops outside buildings.

1. On 12TVL3205, models with the inferred trunk inside a building fall by at least 80%.
2. On 12TVL3205, models flagged by the building cue fall by at least 75%.
3. On 12TVL3205, the merged cue falls by at least half as a share of models.
4. On 12TVL3205, treetops of 5 m and up outside buildings lose no more than 1 percentage point of cover.
5. At least 99% of the reconstructed trees are closed, finite models.
6. Reviewed answers through the combined method: at least 80% of ONE_TREE whole, at least 70% of those wider than 10 m
   whole, and at least 50% of MERGED split. **These answers are no longer fresh.** They only check that changing the mask did
   not undo round two.

Loss of treetops over buildings is reported. The same method is also run on 12TVL2805 to show what the mask alone changes there;
that tile does not count toward the rules.

## Result: close, but two misses

| Rule | Needed | Result | |
|---|---|---|---|
| 1. Trunks inside buildings | down 80% | 64 to 12, down 81.2% | pass |
| 2. Building cue | down 75% | 205 to 57, down 72.2% | **miss**, by 6 models |
| 3. Merged cue, share of models | down half | 21.7% to 5.5%, down 75% | pass |
| 4. Treetops outside buildings covered | down 1 point at most | 96.0% to 96.0% | pass |
| 5. Closed, finite models | 99% | 5,089 of 5,090 | pass |
| 6. ONE_TREE whole | 80% | 63 of 68 (93%) | pass |
| 6. Wide ONE_TREE whole | 70% | 5 of 8 (63%) | **miss**, by 1 tree |
| 6. MERGED split | 50% | 26 of 46 (57%) | pass |

- Rule 6 pools both answer sets. Its counts equal round two's: the new mask took more returns from 17 of the 114 trees and changed
  no outcome. Round two scored the wide trees on the fresh set alone (4 of 5); the seen set had 1 of 3.
- **Cost over roofs:** treetops of 5 m and up over buildings that fall inside an outline drop from 75.9% to 32.1%.
  Over all treetops of that height, cover falls from 95.1% to 93.2%, which would have missed round two's 1-point rule.
- Models rise from 3,083 to 5,089. Those with no October 22 treetop inside rise from 53 to 266 (5.2%).

**What the mask does, on 12TVL2805** (same splitting, not part of the rules):

| | October | Round two mask | This mask |
|---|---:|---:|---:|
| Trunks inside buildings | 84 | 92 | 9 |
| Building cue | 262 | 274 | 49 |
| Merged cue, share | 24.2% | 6.8% | 6.7% |

So the branches kept over roofs were the cause of round two's building miss.

![Before and after](evidence/before-after-3205.png)

## Time and memory

Three segmentations ran together in 11 minutes with desktop apps open, each under 3 GB resident. One tile
alone reached 7.6 GB, so don't plan on the lower figure. Three sets of models built together in 3.5 minutes.

## Reproduce

After the round-two steps:

```
python -B crops2.py combined && python -B calibrate2.py --combined
python -B segment.py 12TVL3205 october && python -B segment.py 12TVL3205 masked
python -B reconstruct.py 12TVL3205 october && python -B reconstruct.py 12TVL3205 masked --split --settings settings2.json
python -B compare.py 12TVL3205 && python -B look.py 12TVL3205 evidence/before-after-3205.png
python -B segment.py 12TVL2805 masked && python -B reconstruct.py 12TVL2805 masked --split --settings settings2.json
python -B compare.py 12TVL2805        (overwrites cftree-runs/compare-12TVL2805.json; filed here as compare-12TVL2805-combined.json)
```
