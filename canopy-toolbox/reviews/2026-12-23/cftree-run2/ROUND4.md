# Fourth round: splitting by height above ground, on steep tile 12TVL3404

Brian asked for this on December 23, after [round three](ROUND3.md). The one change: crowns are split on height above the
terrain instead of elevation. Segments, building mask and `settings2.json` stay the same.

## Rules fixed before any fourth-round result was seen

1. On 12TVL3404, the merged cue falls by at least half as a share of models (now 32.5%).
2. On 12TVL3404, models wider than 25 m fall by at least 80%.
3. On 12TVL3404, models with no October 22 treetop inside are at most 10% of models (over-splitting guard).
4. On 12TVL2805 and 12TVL3205, neither the merged share nor the share with no treetop rises by more than 1 point.
5. Reviewed answers: at least 80% of ONE_TREE whole, at least 50% of MERGED split, and no fewer wide ONE_TREE whole than now
   (5 of 8). These answers are not fresh.
6. At least 99% of the reconstructed trees are closed, finite models.

Local drafts, unvalidated planning estimates. (One sentence here about a related local draft is left out of this copy.) Limits known in advance: the treetops also come from height above
ground, so rules 1 and 3 are not independent evidence; and only three of the reviewed single trees are on 12TVL3402 to 3406.

## Result: a clear gain on steep ground, but it does not pass

| Rule | Needed | Result | |
|---|---|---|---|
| 1. Merged share on 12TVL3404 | down half | 32.5% to 22.1%, down 32% | **miss** |
| 2. Wider than 25 m on 12TVL3404 | down 80% | 32 to 0; widest 60.0 to 20.2 m | pass |
| 3. No treetop inside, 12TVL3404 | 10% at most | 2.2% | pass |
| 4. Level tiles no worse | within 1 point | both shares fell on both tiles | pass |
| 5. ONE_TREE whole / MERGED split | 80% / 50% | 60 of 68 (88%) / 28 of 46 (61%) | pass |
| 5. Wide ONE_TREE whole | 5 of 8 | 4 of 8 | **miss** |
| 6. Closed, finite models | 99% | 2,767 of 2,772 on 12TVL3404 | pass |

On 12TVL3404, the area held by models that look merged fell from 73% to 43%. What is left is mostly low clumps, median 6.7 m tall and
9.8 m wide.

**Chosen after seeing these results:** height above ground is used only where the terrain under a segment rises 3 m or more, October's
STEEP_GROUND cue. On the reviewed trees it scores 61 of 68 whole, 4 of 8 wide and 28 of 46 split, and it leaves level ground nearly as it was.
Only 17 of the 114 reviewed trees stand on ground that steep, so this is weak evidence there.

The outputs behind this page are not included here, and `calibrate2.py` does not have the 3 m rule, so these figures cannot be
repeated from this folder alone.
