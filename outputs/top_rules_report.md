# TOP rules – holdout report

Generated 2026-12-28T11:14:54Z. Tuning 2026-09-12..2026-12-11 (n=11041, halves split at 2026-11-09); holdout 2026-12-12..2026-12-26 (15 days). The learner never reads holdout rows. Flat 1u, draw = loss, ROI −5% = profit × 0.95; hockey/basketball/baseball 3-way quotes re-priced to the 2-way equivalent ("2-way"); "as stored" = published prices. Max DD in units at −5%. CI = bootstrap 95% (1000×) of ROI −5%.

Segment decisions: {'exclude': 100, 'inherit': 47, 'allow': 8}

## Gate in use by TOP

Mode: **shadow**. The learned rules are enforced automatically only when a rebuild keeps >= 3 TOP picks/day on the holdout with ROI −5% > +0% (TOP replay after rules + floor). Otherwise TOP applies the safe gate (tennis and basketball priced below 1.80 excluded, everything else as evaluate()) and each pick records the learned decision (`learnedDecision`, `learnedSegment`).

This build: enforce = False; holdout TOP replay after rules: 3 picks, 0.2/day, ROI -5% +66.5% (needs >= 3/day and > +0%).

**Caveat (holdout leak):** the 1.80 cut of the safe gate was chosen in the data audit, which also looked at the holdout days, so its holdout numbers below ("as applied") are optimistic. It is re-validated forward on the first 14 settled days from 2026-10-27.

### Forward check of the 1.80 cut (2026-10-27..2026-11-09, TOP replay, 2-way)

Status: **NOT confirmed: picks removed by the 1.80 cut were profitable forward - review the cut**

| set | n | picks/day | hit | ROI raw | ROI −5% | CI ROI −5% | max DD |
|---|---|---|---|---|---|---|---|
| removed by the cut | 106 | 106.0 | 68.9% | +5.5% | +3.7% | — | 9.7 |
| kept | 133 | 133.0 | 54.1% | -1.8% | -4.0% | — | 15.76 |
| removed, basketball | 47 | 47.0 | 63.8% | -4.1% | -5.8% | — | 7.89 |
| removed, tennis | 59 | 59.0 | 72.9% | +13.2% | +11.2% | — | 2.89 |

## Candidates TOP could publish (structural gates, grade A/B/C)

### 2-way prices

| set | n | picks/day | hit | ROI raw | ROI −5% | CI ROI −5% | max DD |
|---|---|---|---|---|---|---|---|
| before | 2594 | 172.9 | 55.9% | -7.0% | -8.9% | -11.8 .. -5.9 | 235.13 |
| after (rules + floor) | 4 | 0.3 | 100.0% | +70.8% | +67.2% | +60.1 .. +73.6 | 0.0 |
| as applied (shadow) | 1979 | 131.9 | 53.0% | -8.3% | -10.3% | -13.8 .. -6.5 | 205.98 |

| sport | before n | before hit | before ROI raw | before ROI −5% | after n | after hit | after ROI raw | after ROI −5% |
|---|---|---|---|---|---|---|---|---|
| baseball | 18 | 61.1% | +0.0% | -1.9% | 0 | — | — | — |
| basketball | 655 | 64.3% | -2.2% | -3.8% | 0 | — | — | — |
| football | 1202 | 48.8% | -8.7% | -10.8% | 0 | — | — | — |
| handball | 98 | 56.1% | -7.2% | -9.0% | 0 | — | — | — |
| hockey | 375 | 58.9% | -11.0% | -12.5% | 0 | — | — | — |
| rugby | 14 | 50.0% | -27.2% | -28.4% | 0 | — | — | — |
| tennis | 37 | 64.9% | +0.7% | -1.1% | 0 | — | — | — |
| volleyball | 195 | 63.6% | -6.3% | -7.8% | 4 | 100.0% | +70.8% | +67.2% |

### as stored

| set | n | picks/day | hit | ROI raw | ROI −5% | CI ROI −5% | max DD |
|---|---|---|---|---|---|---|---|
| before | 2594 | 172.9 | 55.9% | -3.9% | -5.9% | — | 163.19 |
| after (rules + floor) | 4 | 0.3 | 100.0% | +70.8% | +67.2% | — | 0.0 |

| sport | before n | before hit | before ROI raw | before ROI −5% | after n | after hit | after ROI raw | after ROI −5% |
|---|---|---|---|---|---|---|---|---|
| baseball | 18 | 61.1% | +1.0% | -1.0% | 0 | — | — | — |
| basketball | 655 | 64.3% | -2.2% | -3.8% | 0 | — | — | — |
| football | 1202 | 48.8% | -8.7% | -10.8% | 0 | — | — | — |
| handball | 98 | 56.1% | -7.2% | -9.0% | 0 | — | — | — |
| hockey | 375 | 58.9% | +10.7% | +8.1% | 0 | — | — | — |
| rugby | 14 | 50.0% | -27.2% | -28.4% | 0 | — | — | — |
| tennis | 37 | 64.9% | +0.7% | -1.1% | 0 | — | — | — |
| volleyball | 195 | 63.6% | -6.3% | -7.8% | 4 | 100.0% | +70.8% | +67.2% |

## TOP replay (current evaluate())

### 2-way prices

| set | n | picks/day | hit | ROI raw | ROI −5% | CI ROI −5% | max DD |
|---|---|---|---|---|---|---|---|
| before | 388 | 25.9 | 76.8% | +18.4% | +16.3% | +9.7 .. +22.8 | 7.34 |
| after (rules + floor) | 3 | 0.2 | 100.0% | +70.0% | +66.5% | +57.0 .. +76.0 | 0.0 |
| as applied (shadow) | 230 | 15.3 | 70.9% | +13.3% | +11.1% | +1.4 .. +20.7 | 8.23 |

| sport | before n | before hit | before ROI raw | before ROI −5% | after n | after hit | after ROI raw | after ROI −5% |
|---|---|---|---|---|---|---|---|---|
| baseball | 8 | 75.0% | +15.0% | +13.0% | 0 | — | — | — |
| basketball | 157 | 86.0% | +29.3% | +27.2% | 0 | — | — | — |
| football | 51 | 41.2% | -9.0% | -11.5% | 0 | — | — | — |
| handball | 13 | 84.6% | +40.3% | +37.5% | 0 | — | — | — |
| hockey | 81 | 71.6% | +3.8% | +2.2% | 0 | — | — | — |
| tennis | 14 | 92.9% | +41.6% | +39.1% | 0 | — | — | — |
| volleyball | 64 | 84.4% | +22.9% | +20.9% | 3 | 100.0% | +70.0% | +66.5% |

### as stored

| set | n | picks/day | hit | ROI raw | ROI −5% | CI ROI −5% | max DD |
|---|---|---|---|---|---|---|---|
| before | 388 | 25.9 | 76.8% | +23.7% | +21.4% | — | 6.57 |
| after (rules + floor) | 3 | 0.2 | 100.0% | +70.0% | +66.5% | — | 0.0 |

| sport | before n | before hit | before ROI raw | before ROI −5% | after n | after hit | after ROI raw | after ROI −5% |
|---|---|---|---|---|---|---|---|---|
| baseball | 8 | 75.0% | +17.3% | +15.2% | 0 | — | — | — |
| basketball | 157 | 86.0% | +29.3% | +27.2% | 0 | — | — | — |
| football | 51 | 41.2% | -9.0% | -11.5% | 0 | — | — | — |
| handball | 13 | 84.6% | +40.3% | +37.5% | 0 | — | — | — |
| hockey | 81 | 71.6% | +29.0% | +26.1% | 0 | — | — | — |
| tennis | 14 | 92.9% | +41.6% | +39.1% | 0 | — | — | — |
| volleyball | 64 | 84.4% | +22.9% | +20.9% | 3 | 100.0% | +70.0% | +66.5% |

## Published TOP files in the holdout window

126 published (not withdrawn), 0 joined to settled holdout rows.

| set | n | picks/day | hit | ROI raw | ROI −5% | CI ROI −5% | max DD |
|---|---|---|---|---|---|---|---|
| as stored | 0 | 0.0 | — | — | — | — | 0.0 |
| 2-way | 0 | 0.0 | — | — | — | — | 0.0 |

## Rules (tuning window, non-inherit segments)

| segment | level | n | hit | ROI −5% | H1 | H2 | decision | pCal | floor |
|---|---|---|---|---|---|---|---|---|---|
| baseball | sport | 141 | 59.6% | -10.2% | -9.7% | -12.7% | exclude | — | — |
| baseball|1.4-1.6 | sport×band | 59 | 54.2% | -19.7% | -19.2% | -24.5% | exclude | — | — |
| baseball|grade:B | sport×grade | 69 | 58.0% | -13.2% | -13.0% | -13.8% | exclude | — | — |
| baseball|grade:C | sport×grade | 52 | 51.9% | -20.9% | -19.8% | -31.3% | exclude | — | — |
| baseball|tier:T1 | sport×tier | 87 | 60.9% | -11.4% | -11.4% | — | exclude | — | — |
| baseball|tier:T2 | sport×tier | 54 | 57.4% | -8.2% | -5.1% | -12.7% | exclude | — | — |
| basketball | sport | 1987 | 63.8% | -3.5% | -2.2% | -4.5% | exclude | — | — |
| basketball|1.0-1.4 | sport×band | 352 | 74.7% | -0.8% | -1.9% | +0.1% | exclude | — | — |
| basketball|1.0-1.4|away | sport×band×side | 117 | 69.2% | -8.1% | -8.2% | -7.9% | exclude | — | — |
| basketball|1.0-1.4|home | sport×band×side | 235 | 77.4% | +2.9% | +1.8% | +3.7% | allow | 0.774 | 1.31 |
| basketball|1.4-1.6 | sport×band | 863 | 65.1% | -5.1% | -7.0% | -3.8% | exclude | — | — |
| basketball|1.4-1.6|away | sport×band×side | 318 | 62.6% | -9.0% | -12.0% | -6.3% | exclude | — | — |
| basketball|1.4-1.6|home | sport×band×side | 545 | 66.6% | -2.9% | -3.5% | -2.5% | exclude | — | — |
| basketball|1.6-1.8 | sport×band | 516 | 59.1% | -3.3% | +3.8% | -9.2% | exclude | — | — |
| basketball|1.6-1.8|away | sport×band×side | 232 | 60.8% | -0.5% | +9.4% | -7.6% | exclude | — | — |
| basketball|1.6-1.8|home | sport×band×side | 284 | 57.7% | -5.5% | -0.1% | -10.8% | exclude | — | — |
| basketball|1.8-2.0 | sport×band | 255 | 53.7% | -2.8% | +0.1% | -4.8% | exclude | — | — |
| basketball|1.8-2.0|away | sport×band×side | 95 | 52.6% | -5.1% | +4.0% | -11.7% | exclude | — | — |
| basketball|1.8-2.0|home | sport×band×side | 160 | 54.4% | -1.4% | -2.2% | -0.7% | exclude | — | — |
| basketball|grade:A | sport×grade | 219 | 67.1% | +3.3% | -4.9% | +6.3% | exclude | — | — |
| basketball|grade:B | sport×grade | 903 | 66.7% | +0.1% | -1.0% | +0.9% | exclude | — | — |
| basketball|grade:C | sport×grade | 865 | 60.0% | -9.1% | -2.9% | -15.4% | exclude | — | — |
| basketball|tier:T1 | sport×tier | 137 | 60.6% | -7.9% | -4.7% | -10.1% | exclude | — | — |
| basketball|tier:T2 | sport×tier | 1523 | 62.7% | -5.1% | -4.6% | -5.5% | exclude | — | — |
| basketball|tier:T3 | sport×tier | 327 | 70.3% | +5.8% | +10.8% | +2.2% | allow | 0.703 | 1.45 |
| football | sport | 5339 | 52.1% | -5.8% | -3.6% | -8.3% | exclude | — | — |
| football|1.4-1.6 | sport×band | 751 | 63.9% | -3.3% | -1.8% | -4.8% | exclude | — | — |
| football|1.4-1.6|away | sport×band×side | 264 | 67.8% | +2.4% | +1.4% | +3.8% | allow | 0.678 | 1.51 |
| football|1.4-1.6|home | sport×band×side | 487 | 61.8% | -6.5% | -4.0% | -8.5% | exclude | — | — |
| football|1.6-1.8 | sport×band | 1510 | 56.4% | -6.8% | -7.7% | -5.9% | exclude | — | — |
| football|1.6-1.8|away | sport×band×side | 550 | 57.8% | -4.4% | -3.1% | -5.8% | exclude | — | — |
| football|1.6-1.8|home | sport×band×side | 960 | 55.5% | -8.2% | -10.3% | -5.9% | exclude | — | — |
| football|1.8-2.0 | sport×band | 1164 | 52.7% | -3.3% | +0.5% | -7.3% | exclude | — | — |
| football|1.8-2.0|away | sport×band×side | 522 | 54.0% | -0.7% | +6.2% | -7.8% | exclude | — | — |
| football|1.8-2.0|home | sport×band×side | 642 | 51.6% | -5.4% | -4.0% | -6.8% | exclude | — | — |
| football|2.0-2.5 | sport×band | 1791 | 44.7% | -6.2% | -3.1% | -9.9% | exclude | — | — |
| football|2.0-2.5|away | sport×band×side | 898 | 44.4% | -6.4% | -4.3% | -8.9% | exclude | — | — |
| football|2.0-2.5|home | sport×band×side | 893 | 44.9% | -6.0% | -1.8% | -10.9% | exclude | — | — |
| football|2.5+ | sport×band | 123 | 29.3% | -27.9% | -10.7% | -43.3% | exclude | — | — |
| football|2.5+|away | sport×band×side | 72 | 29.2% | -27.7% | -9.9% | -42.8% | exclude | — | — |
| football|2.5+|home | sport×band×side | 51 | 29.4% | -28.2% | -11.8% | -44.0% | exclude | — | — |
| football|grade:A | sport×grade | 173 | 53.2% | -7.2% | -5.1% | -9.1% | exclude | — | — |
| football|grade:B | sport×grade | 1765 | 53.9% | -3.5% | +1.7% | -8.5% | exclude | — | — |
| football|grade:C | sport×grade | 3401 | 51.1% | -7.0% | -6.0% | -8.1% | exclude | — | — |
| football|tier:T1 | sport×tier | 728 | 48.5% | -12.1% | -12.6% | -11.7% | exclude | — | — |
| football|tier:T2 | sport×tier | 3543 | 53.2% | -4.0% | -1.5% | -6.8% | exclude | — | — |
| football|tier:T3 | sport×tier | 1068 | 50.7% | -7.7% | -4.8% | -11.0% | exclude | — | — |
| handball | sport | 372 | 56.2% | -7.7% | -1.8% | -12.7% | exclude | — | — |
| handball|1.4-1.6 | sport×band | 95 | 60.0% | -10.4% | -8.0% | -12.8% | exclude | — | — |
| handball|1.4-1.6|home | sport×band×side | 56 | 53.6% | -19.5% | -6.3% | -30.8% | exclude | — | — |
| handball|1.6-1.8 | sport×band | 168 | 57.7% | -5.9% | +4.6% | -13.9% | exclude | — | — |
| handball|1.6-1.8|away | sport×band×side | 54 | 55.6% | -10.3% | +9.3% | -31.3% | exclude | — | — |
| handball|1.6-1.8|home | sport×band×side | 114 | 58.8% | -3.8% | +1.7% | -7.3% | exclude | — | — |
| handball|1.8-2.0 | sport×band | 103 | 52.4% | -4.9% | -0.9% | -7.7% | exclude | — | — |
| handball|1.8-2.0|home | sport×band×side | 66 | 48.5% | -11.4% | -2.1% | -17.4% | exclude | — | — |
| handball|grade:B | sport×grade | 155 | 61.9% | +1.2% | +14.4% | -9.1% | exclude | — | — |
| handball|grade:C | sport×grade | 177 | 49.7% | -17.4% | -11.1% | -23.8% | exclude | — | — |
| handball|tier:T2 | sport×tier | 273 | 59.7% | -2.1% | +6.5% | -8.0% | exclude | — | — |
| handball|tier:T3 | sport×tier | 99 | 46.5% | -23.4% | -18.3% | -29.9% | exclude | — | — |
| hockey | sport | 1809 | 60.9% | -9.3% | -7.3% | -11.1% | exclude | — | — |
| hockey|1.0-1.4 | sport×band | 471 | 69.0% | -10.7% | -8.9% | -13.2% | exclude | — | — |
| hockey|1.0-1.4|away | sport×band×side | 190 | 64.2% | -16.5% | -17.3% | -15.3% | exclude | — | — |
| hockey|1.0-1.4|home | sport×band×side | 281 | 72.2% | -6.8% | -3.3% | -11.8% | exclude | — | — |
| hockey|1.4-1.6 | sport×band | 665 | 60.2% | -11.5% | -6.8% | -15.1% | exclude | — | — |
| hockey|1.4-1.6|away | sport×band×side | 264 | 56.4% | -16.9% | -14.4% | -18.9% | exclude | — | — |
| hockey|1.4-1.6|home | sport×band×side | 401 | 62.6% | -7.9% | -1.9% | -12.5% | exclude | — | — |
| hockey|1.6-1.8 | sport×band | 578 | 56.9% | -5.6% | -3.5% | -7.4% | exclude | — | — |
| hockey|1.6-1.8|away | sport×band×side | 263 | 57.8% | -4.2% | -3.4% | -4.9% | exclude | — | — |
| hockey|1.6-1.8|home | sport×band×side | 315 | 56.2% | -6.7% | -3.7% | -9.4% | exclude | — | — |
| hockey|1.8-2.0 | sport×band | 89 | 47.2% | -15.3% | -23.9% | -5.7% | exclude | — | — |
| hockey|1.8-2.0|home | sport×band×side | 51 | 45.1% | -18.8% | -26.8% | -9.9% | exclude | — | — |
| hockey|grade:A | sport×grade | 284 | 68.3% | +2.7% | +3.8% | +2.2% | allow | 0.683 | 1.49 |
| hockey|grade:B | sport×grade | 838 | 61.1% | -9.6% | -6.3% | -12.1% | exclude | — | — |
| hockey|grade:C | sport×grade | 687 | 57.5% | -13.9% | -10.5% | -19.5% | exclude | — | — |
| hockey|tier:T1 | sport×tier | 135 | 63.7% | -1.2% | +1.3% | -5.2% | exclude | — | — |
| hockey|tier:T2 | sport×tier | 1545 | 61.2% | -9.1% | -6.8% | -11.3% | exclude | — | — |
| hockey|tier:T3 | sport×tier | 129 | 53.5% | -19.5% | -30.2% | -13.0% | exclude | — | — |
| rugby | sport | 59 | 66.1% | -5.5% | -10.4% | +0.8% | exclude | — | — |
| rugby|tier:T2 | sport×tier | 58 | 65.5% | -6.2% | -11.9% | +0.8% | exclude | — | — |
| tennis | sport | 818 | 59.8% | -9.5% | -11.7% | -5.7% | exclude | — | — |
| tennis|1.0-1.4 | sport×band | 107 | 69.2% | -7.1% | -12.5% | +0.8% | exclude | — | — |
| tennis|1.0-1.4|home | sport×band×side | 68 | 64.7% | -13.3% | -26.0% | +2.9% | exclude | — | — |
| tennis|1.4-1.6 | sport×band | 385 | 61.6% | -10.5% | -9.8% | -11.7% | exclude | — | — |
| tennis|1.4-1.6|away | sport×band×side | 167 | 59.9% | -13.0% | -14.0% | -11.5% | exclude | — | — |
| tennis|1.4-1.6|home | sport×band×side | 218 | 62.8% | -8.5% | -6.8% | -11.9% | exclude | — | — |
| tennis|1.6-1.8 | sport×band | 260 | 56.2% | -8.0% | -11.1% | -2.9% | exclude | — | — |
| tennis|1.6-1.8|away | sport×band×side | 101 | 57.4% | -5.9% | -7.4% | -3.8% | exclude | — | — |
| tennis|1.6-1.8|home | sport×band×side | 159 | 55.3% | -9.3% | -13.3% | -2.3% | exclude | — | — |
| tennis|1.8-2.0 | sport×band | 66 | 48.5% | -13.5% | -23.1% | +5.7% | exclude | — | — |
| tennis|grade:A | sport×grade | 109 | 63.3% | -0.9% | -3.9% | +2.1% | exclude | — | — |
| tennis|grade:B | sport×grade | 280 | 65.0% | -2.4% | -4.0% | -0.6% | exclude | — | — |
| tennis|grade:C | sport×grade | 429 | 55.5% | -16.3% | -16.7% | -15.1% | exclude | — | — |
| tennis|tier:T2 | sport×tier | 210 | 54.3% | -17.9% | -26.2% | -9.7% | exclude | — | — |
| tennis|tier:T? | sport×tier | 566 | 60.8% | -8.0% | -8.9% | -6.0% | exclude | — | — |
| volleyball | sport | 516 | 67.6% | +0.1% | +7.7% | -2.3% | exclude | — | — |
| volleyball|1.0-1.4 | sport×band | 151 | 71.5% | -6.0% | +0.6% | -9.0% | exclude | — | — |
| volleyball|1.0-1.4|away | sport×band×side | 69 | 68.1% | -10.5% | -1.4% | -14.2% | exclude | — | — |
| volleyball|1.0-1.4|home | sport×band×side | 82 | 74.4% | -2.3% | +2.0% | -4.4% | exclude | — | — |
| volleyball|1.4-1.6 | sport×band | 212 | 63.2% | -8.1% | +13.1% | -14.2% | exclude | — | — |
| volleyball|1.4-1.6|away | sport×band×side | 89 | 55.1% | -19.6% | -3.6% | -23.6% | exclude | — | — |
| volleyball|1.4-1.6|home | sport×band×side | 123 | 69.1% | +0.2% | +23.4% | -7.0% | exclude | — | — |
| volleyball|1.6-1.8 | sport×band | 112 | 69.6% | +14.7% | +7.4% | +16.6% | allow | 0.696 | 1.6 |
| volleyball|1.6-1.8|home | sport×band×side | 79 | 67.1% | +10.3% | +9.7% | +10.4% | allow | 0.672 | 1.6 |
| volleyball|grade:A | sport×grade | 77 | 72.7% | +7.3% | +15.7% | +6.0% | allow | 0.726 | 1.4 |
| volleyball|grade:B | sport×grade | 249 | 67.1% | -1.6% | +4.3% | -3.5% | exclude | — | — |
| volleyball|grade:C | sport×grade | 190 | 66.3% | -0.5% | +10.0% | -4.8% | exclude | — | — |
| volleyball|tier:T2 | sport×tier | 309 | 69.6% | +3.5% | +6.5% | +2.8% | allow | 0.696 | 1.47 |
| volleyball|tier:T3 | sport×tier | 207 | 64.7% | -4.9% | +8.8% | -11.1% | exclude | — | — |

## Context (not used for decisions)

Livesport-era qualified graded rows up to tuning.end (older engine, grade semantics differ):

| sport | n | hit | ROI −5% |
|---|---|---|---|
| baseball | 590 | 58.5% | +6.8% |
| basketball | 5547 | 62.3% | +0.7% |
| football | 17056 | 41.8% | -6.4% |
| handball | 1188 | 66.5% | +3.3% |
| hockey | 2796 | 62.1% | -4.6% |
| tennis | 1465 | 60.6% | -8.0% |
| volleyball | 1615 | 70.6% | -2.9% |

Supabase cross-check (settled predictions in tuning window): {'skipped': 'SUPABASE_URL / key not set'}
