# November building outlines checked against the raw LiDAR (December 23, 2026)

A desk check of the 24,858 outlines in `footprints-20261110`. Same 2023 flight, no field check. No outline was changed.

**What is independent here.** The outlines came from three classifiers' building labels. This check ignores those labels and the
outlines' own rules, and uses physical evidence in the raw returns: whether pulses pass through, how smooth the surface is,
near-infrared colour and whether any pulse reaches the ground. It cannot show changes since 2023, or errors in the flight itself.
**The December tree models are not evidence.** That run removed everything inside these outlines before it looked for trees.

## Test of the test
9,566 outlines were also placed 15 to 40 m away, on ground clear of every outline. A roof was reported for 0.0% of those 42 m2 and up and 0.7% of the
smaller ones, and it stays near zero under trees. "Covered, under leaves" is much weaker: 1.7% of all decoys get it, but 11% of those mostly
under tree crowns and 19% of those almost entirely under them.

## Results
| Verdict | Outlines | Meaning |
|---|---:|---|
| Roof | 23,389 | Roof surface over at least 30% of the outline. Says a building is there, not that the shape is right |
| Covered, under leaves | 1,045 | Few pulses reach the ground. Likely buildings, not confirmed |
| Unsettled | 225 | Mostly small sheds in the sample looked at |
| Ground shows through | 142 | Often a see-through structure such as a greenhouse. **Not a list to delete** |
| Thin strip | 51 | Under about 1 m wide for most of its area |
| No data | 6 | |

- **Roof missing inside outlines:** 260 holes in 133 outlines, 29,071 m2. Nineteen outlines are missing 100 m2 or more each.
- **Lower levels, left as holes:** 11 holes (5,141 m2) sit more than 3 m below the roof around them: a parking deck, courtyards and podiums.
- **Surfaces beside outlines:** 47 of 42 m2 and up, 19,770 m2. By eye, four are parking decks (3,441, 3,044, 1,356 and 268 m2) and two are a raised
  drive (277 and 270 m2). The other 41 (about 11,100 m2) are candidates for missing roof. Each needs a look.
- **Standing apart from every outline:** 359 surfaces, mostly parked trailers, containers and RVs. At least two real structures have no outline:
  near (428860, 4502875), at least 229 m2, and a fabric building near (424018, 4504099), about 100 m2.

**What the outside search cannot see.** Run on known outlines, it finds 99% of those over 100 m2, 91% of 42 to 100 m2, 61% of 20 to 42 m2 and 11% of smaller
ones, and only 27% of buildings under leaves. A missed shed, or a house under trees, could still be missing.

`fix-list.csv` has every case with its outline ID and EPSG:6341 position. `drop_m` is how far a piece sits below its surroundings. Totals: `summary.json`.

A separate agent recomputed the evidence for four tiles with its own code (identical) and corrected an earlier version of these results.

## Files
`surface.py` builds the citywide evidence (about 100 seconds). `check.py` scores it (about 20 seconds). It also reads a local tree draft that is
not in this repo, only to set aside surfaces under tree crowns, so the results cannot be repeated from this folder alone. Outputs are in `cftree-runs/footprints/`
(outside Git): `check.gpkg` with layers `outlines`, `holes` and `roof_outside`.

## Repaired copy (draft)
`repair.py` fills the 260 roofed holes in a copy, `cftree-runs/footprints/footprints-20261223-draft.gpkg`. 133 outlines gain 29,034 m2; the other
24,725 and the November file are unchanged. 1 ground-level pocket(s) inside a filled hole (39.5 m2) stay open. `ROOF_H50` is not
recomputed and is off on a few repaired outlines, most on MB002439 and MB020589. `REPAIR` and `REPAIR_M2` mark them. `page.py` makes the `review/` page (published privately, answers in its database) with the 19 largest repairs, 41 possible
pieces and 2 structures with no outline, for Brian's answers.

## Second draft (December 24, 2026)
`tidy.py` starts again from the November file and writes `cftree-runs/footprints/footprints-20261223-draft2.gpkg`. It is a draft, checked against the 2023
flight only.

- **Review answers** (`answers.csv`): 39 pieces added and drawn out to the roof edge, P38 left out, and one new outline (MB024859). MB002439 and MB008774
  stay open. The three "Not sure" cases (MB010353, P01 and M2) are left as they were.
- **Fragments:** 1,002 strips joined the neighbour whose LoD2.2 roof plane they lie on (`planes.py` reads the planes), 657 other bits were trimmed, and
  959 specks and 1,389 slits were closed. 75 outlines were absorbed; the `retired` layer keeps their attributes and says where each went.

| | November | Second draft |
|---|---:|---:|
| Outlines | 24,858 | 24,784 |
| Parts under 1.2 m wide | 1,588 | 105 |
| Holes under 4 m2 | 1,168 | 30 |
| Overlap, m2 | 0.07 | 0.25 |

3,235 outlines changed. A separate agent measured the table and passed all eight checks.

**Limits**
- About 217 m2 of smooth roof was trimmed away. Four absorbed outlines lost 12 to 45% of their area: MB005213, MB022644, MB023492 and MB023522.
- 47 outlines are now two or more separate blocks under one ID, where a thin link between them was removed.
- 44 rows in `changes` marked "strip moved" were altered again by a later step, so read that layer as a log, not as final shapes.
- `ROOF_H50_NEW` is a fresh median roof height on changed rows. The original `ROOF_H50` columns are untouched.
- The LoD2.2 models have not been rebuilt on these outlines.

`page2.py` makes the second review round: 20 open cases, 40 added pieces and 24 samples of the cleanup.
