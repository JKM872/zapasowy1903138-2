# TOP rules – holdout report

Generated 2026-12-21T10:25:50Z. Tuning 2026-09-12..2026-12-04 (n=9896, halves split at 2026-11-07); holdout 2026-12-05..2026-12-19 (15 days). The learner never reads holdout rows. Flat 1u, draw = loss, ROI −5% = profit × 0.95; hockey/basketball/baseball 3-way quotes re-priced to the 2-way equivalent ("2-way"); "as stored" = published prices. Max DD in units at −5%. CI = bootstrap 95% (1000×) of ROI −5%.

Segment decisions: {'exclude': 98, 'inherit': 50, 'allow': 5}

## Gate in use by TOP

Mode: **shadow**. The learned rules are enforced automatically only when a rebuild keeps >= 3 TOP picks/day on the holdout with ROI −5% > +0% (TOP replay after rules + floor). Otherwise TOP applies the safe gate (tennis and basketball priced below 1.80 excluded, everything else as evaluate()) and each pick records the learned decision (`learnedDecision`, `learnedSegment`).

This build: enforce = False; holdout TOP replay after rules: 2 picks, 0.1/day, ROI -5% -19.1% (needs >= 3/day and > +0%).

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
| before | 2406 | 160.4 | 58.0% | -5.4% | -7.2% | -10.5 .. -4.1 | 174.0 |
| after (rules + floor) | 12 | 0.8 | 66.7% | +15.8% | +13.3% | -43.4 .. +56.0 | 3.0 |
| as applied (shadow) | 1738 | 115.9 | 54.3% | -7.9% | -9.7% | -13.4 .. -5.9 | 171.5 |

| sport | before n | before hit | before ROI raw | before ROI −5% | after n | after hit | after ROI raw | after ROI −5% |
|---|---|---|---|---|---|---|---|---|
| baseball | 25 | 64.0% | +5.1% | +3.1% | 0 | — | — | — |
| basketball | 691 | 66.9% | +2.0% | +0.3% | 0 | — | — | — |
| football | 943 | 49.9% | -8.1% | -10.2% | 0 | — | — | — |
| handball | 89 | 53.9% | -9.3% | -11.1% | 0 | — | — | — |
| hockey | 402 | 57.7% | -13.5% | -15.0% | 0 | — | — | — |
| rugby | 14 | 50.0% | -24.9% | -26.1% | 0 | — | — | — |
| tennis | 57 | 66.7% | +1.6% | -0.2% | 0 | — | — | — |
| volleyball | 185 | 65.4% | -1.9% | -3.5% | 12 | 66.7% | +15.8% | +13.3% |

### as stored

| set | n | picks/day | hit | ROI raw | ROI −5% | CI ROI −5% | max DD |
|---|---|---|---|---|---|---|---|
| before | 2406 | 160.4 | 58.0% | -1.5% | -3.5% | — | 87.22 |
| after (rules + floor) | 12 | 0.8 | 66.7% | +15.8% | +13.3% | — | 3.0 |

| sport | before n | before hit | before ROI raw | before ROI −5% | after n | after hit | after ROI raw | after ROI −5% |
|---|---|---|---|---|---|---|---|---|
| baseball | 25 | 64.0% | +7.7% | +5.5% | 0 | — | — | — |
| basketball | 691 | 66.9% | +2.0% | +0.3% | 0 | — | — | — |
| football | 943 | 49.9% | -8.1% | -10.2% | 0 | — | — | — |
| handball | 89 | 53.9% | -9.3% | -11.1% | 0 | — | — | — |
| hockey | 402 | 57.7% | +9.9% | +7.3% | 0 | — | — | — |
| rugby | 14 | 50.0% | -24.9% | -26.1% | 0 | — | — | — |
| tennis | 57 | 66.7% | +1.6% | -0.2% | 0 | — | — | — |
| volleyball | 185 | 65.4% | -1.9% | -3.5% | 12 | 66.7% | +15.8% | +13.3% |

## TOP replay (current evaluate())

### 2-way prices

| set | n | picks/day | hit | ROI raw | ROI −5% | CI ROI −5% | max DD |
|---|---|---|---|---|---|---|---|
| before | 417 | 27.8 | 79.4% | +22.3% | +20.2% | +14.5 .. +26.8 | 6.06 |
| after (rules + floor) | 2 | 0.1 | 50.0% | -17.5% | -19.1% | -100.0 .. +61.7 | 1.0 |
| as applied (shadow) | 231 | 15.4 | 73.6% | +17.5% | +15.3% | +6.1 .. +25.2 | 5.58 |

| sport | before n | before hit | before ROI raw | before ROI −5% | after n | after hit | after ROI raw | after ROI −5% |
|---|---|---|---|---|---|---|---|---|
| baseball | 12 | 75.0% | +16.0% | +13.9% | 0 | — | — | — |
| basketball | 176 | 87.5% | +32.1% | +29.8% | 0 | — | — | — |
| football | 47 | 42.6% | -7.1% | -9.6% | 0 | — | — | — |
| handball | 15 | 93.3% | +54.3% | +51.2% | 0 | — | — | — |
| hockey | 78 | 76.9% | +11.8% | +10.0% | 0 | — | — | — |
| rugby | 1 | 100.0% | +47.8% | +45.4% | 0 | — | — | — |
| tennis | 24 | 87.5% | +32.1% | +29.9% | 0 | — | — | — |
| volleyball | 64 | 81.2% | +19.6% | +17.7% | 2 | 50.0% | -17.5% | -19.1% |

### as stored

| set | n | picks/day | hit | ROI raw | ROI −5% | CI ROI −5% | max DD |
|---|---|---|---|---|---|---|---|
| before | 417 | 27.8 | 79.4% | +28.0% | +25.5% | — | 5.42 |
| after (rules + floor) | 2 | 0.1 | 50.0% | -17.5% | -19.1% | — | 1.0 |

| sport | before n | before hit | before ROI raw | before ROI −5% | after n | after hit | after ROI raw | after ROI −5% |
|---|---|---|---|---|---|---|---|---|
| baseball | 12 | 75.0% | +17.5% | +15.3% | 0 | — | — | — |
| basketball | 176 | 87.5% | +32.1% | +29.8% | 0 | — | — | — |
| football | 47 | 42.6% | -7.1% | -9.6% | 0 | — | — | — |
| handball | 15 | 93.3% | +54.3% | +51.2% | 0 | — | — | — |
| hockey | 78 | 76.9% | +41.7% | +38.5% | 0 | — | — | — |
| rugby | 1 | 100.0% | +47.8% | +45.4% | 0 | — | — | — |
| tennis | 24 | 87.5% | +32.1% | +29.9% | 0 | — | — | — |
| volleyball | 64 | 81.2% | +19.6% | +17.7% | 2 | 50.0% | -17.5% | -19.1% |

## Published TOP files in the holdout window

141 published (not withdrawn), 14 joined to settled holdout rows.

| set | n | picks/day | hit | ROI raw | ROI −5% | CI ROI −5% | max DD |
|---|---|---|---|---|---|---|---|
| as stored | 14 | 0.9 | 57.1% | -3.4% | -5.4% | — | 3.47 |
| 2-way | 14 | 0.9 | 57.1% | -12.0% | -13.6% | — | 3.8 |

## Rules (tuning window, non-inherit segments)

| segment | level | n | hit | ROI −5% | H1 | H2 | decision | pCal | floor |
|---|---|---|---|---|---|---|---|---|---|
| baseball | sport | 132 | 59.1% | -11.5% | -9.7% | -27.7% | exclude | — | — |
| baseball|1.4-1.6 | sport×band | 58 | 53.4% | -20.8% | -19.2% | -38.1% | exclude | — | — |
| baseball|grade:B | sport×grade | 65 | 55.4% | -17.8% | -13.0% | -47.4% | exclude | — | — |
| baseball|tier:T1 | sport×tier | 87 | 60.9% | -11.4% | -11.4% | — | exclude | — | — |
| basketball | sport | 1670 | 62.7% | -5.0% | -2.8% | -6.7% | exclude | — | — |
| basketball|1.0-1.4 | sport×band | 288 | 72.2% | -4.1% | -4.2% | -4.1% | exclude | — | — |
| basketball|1.0-1.4|away | sport×band×side | 97 | 67.0% | -10.9% | -9.7% | -12.6% | exclude | — | — |
| basketball|1.0-1.4|home | sport×band×side | 191 | 74.9% | -0.7% | -0.6% | -0.7% | exclude | — | — |
| basketball|1.4-1.6 | sport×band | 720 | 64.3% | -6.3% | -6.9% | -5.9% | exclude | — | — |
| basketball|1.4-1.6|away | sport×band×side | 264 | 61.4% | -10.8% | -12.8% | -8.8% | exclude | — | — |
| basketball|1.4-1.6|home | sport×band×side | 456 | 66.0% | -3.7% | -2.5% | -4.5% | exclude | — | — |
| basketball|1.6-1.8 | sport×band | 441 | 58.3% | -4.7% | +2.5% | -9.9% | exclude | — | — |
| basketball|1.6-1.8|away | sport×band×side | 200 | 60.5% | -1.0% | +11.4% | -8.2% | exclude | — | — |
| basketball|1.6-1.8|home | sport×band×side | 241 | 56.4% | -7.7% | -3.4% | -11.6% | exclude | — | — |
| basketball|1.8-2.0 | sport×band | 221 | 53.8% | -2.5% | +2.6% | -6.1% | exclude | — | — |
| basketball|1.8-2.0|away | sport×band×side | 81 | 51.9% | -6.7% | +9.5% | -17.8% | exclude | — | — |
| basketball|1.8-2.0|home | sport×band×side | 140 | 55.0% | -0.0% | -1.3% | +0.9% | exclude | — | — |
| basketball|grade:A | sport×grade | 191 | 65.4% | +1.4% | -1.4% | +2.3% | exclude | — | — |
| basketball|grade:B | sport×grade | 735 | 63.9% | -3.7% | -1.6% | -5.1% | exclude | — | — |
| basketball|grade:C | sport×grade | 744 | 60.8% | -7.9% | -3.8% | -12.2% | exclude | — | — |
| basketball|tier:T1 | sport×tier | 123 | 60.2% | -8.3% | -17.0% | -3.7% | exclude | — | — |
| basketball|tier:T2 | sport×tier | 1296 | 61.7% | -6.6% | -4.2% | -8.6% | exclude | — | — |
| basketball|tier:T3 | sport×tier | 251 | 69.3% | +5.0% | +10.0% | +1.1% | allow | 0.693 | 1.47 |
| football | sport | 4892 | 52.3% | -5.4% | -3.2% | -7.1% | exclude | — | — |
| football|1.4-1.6 | sport×band | 689 | 63.1% | -4.5% | -2.0% | -6.4% | exclude | — | — |
| football|1.4-1.6|away | sport×band×side | 243 | 67.1% | +1.3% | +3.2% | -0.5% | exclude | — | — |
| football|1.4-1.6|home | sport×band×side | 446 | 61.0% | -7.7% | -5.5% | -9.1% | exclude | — | — |
| football|1.6-1.8 | sport×band | 1389 | 56.9% | -5.9% | -7.6% | -4.6% | exclude | — | — |
| football|1.6-1.8|away | sport×band×side | 507 | 58.4% | -3.4% | +0.5% | -6.4% | exclude | — | — |
| football|1.6-1.8|home | sport×band×side | 882 | 56.0% | -7.4% | -12.3% | -3.6% | exclude | — | — |
| football|1.8-2.0 | sport×band | 1058 | 52.9% | -2.8% | -1.6% | -3.7% | exclude | — | — |
| football|1.8-2.0|away | sport×band×side | 476 | 54.4% | -0.1% | +5.7% | -4.0% | exclude | — | — |
| football|1.8-2.0|home | sport×band×side | 582 | 51.7% | -5.0% | -7.3% | -3.4% | exclude | — | — |
| football|2.0-2.5 | sport×band | 1640 | 45.0% | -5.4% | -1.1% | -9.0% | exclude | — | — |
| football|2.0-2.5|away | sport×band×side | 823 | 44.7% | -5.7% | -5.2% | -6.1% | exclude | — | — |
| football|2.0-2.5|home | sport×band×side | 817 | 45.3% | -5.2% | +3.1% | -11.9% | exclude | — | — |
| football|2.5+ | sport×band | 116 | 29.3% | -27.8% | -3.3% | -44.0% | exclude | — | — |
| football|2.5+|away | sport×band×side | 67 | 29.9% | -26.1% | -0.5% | -41.4% | exclude | — | — |
| football|grade:A | sport×grade | 149 | 52.3% | -8.1% | -3.6% | -11.5% | exclude | — | — |
| football|grade:B | sport×grade | 1604 | 54.6% | -2.2% | +3.6% | -5.9% | exclude | — | — |
| football|grade:C | sport×grade | 3139 | 51.1% | -6.9% | -6.1% | -7.6% | exclude | — | — |
| football|tier:T1 | sport×tier | 648 | 48.9% | -11.7% | -9.4% | -13.5% | exclude | — | — |
| football|tier:T2 | sport×tier | 3242 | 53.4% | -3.5% | -0.6% | -5.7% | exclude | — | — |
| football|tier:T3 | sport×tier | 1002 | 50.7% | -7.7% | -7.8% | -7.6% | exclude | — | — |
| handball | sport | 328 | 55.8% | -8.6% | -1.3% | -14.7% | exclude | — | — |
| handball|1.4-1.6 | sport×band | 85 | 60.0% | -10.3% | -3.6% | -16.9% | exclude | — | — |
| handball|1.4-1.6|home | sport×band×side | 52 | 55.8% | -16.1% | -0.8% | -28.2% | exclude | — | — |
| handball|1.6-1.8 | sport×band | 150 | 57.3% | -6.5% | +8.4% | -19.2% | exclude | — | — |
| handball|1.6-1.8|away | sport×band×side | 50 | 56.0% | -9.5% | +7.5% | -29.6% | exclude | — | — |
| handball|1.6-1.8|home | sport×band×side | 100 | 58.0% | -5.0% | +8.9% | -15.1% | exclude | — | — |
| handball|1.8-2.0 | sport×band | 88 | 51.1% | -7.5% | -12.1% | -4.4% | exclude | — | — |
| handball|1.8-2.0|home | sport×band×side | 54 | 46.3% | -15.3% | -18.1% | -13.7% | exclude | — | — |
| handball|grade:B | sport×grade | 134 | 59.7% | -2.7% | +15.3% | -16.9% | exclude | — | — |
| handball|grade:C | sport×grade | 158 | 51.3% | -15.1% | -10.1% | -20.3% | exclude | — | — |
| handball|tier:T2 | sport×tier | 235 | 60.4% | -1.2% | +6.5% | -8.3% | exclude | — | — |
| handball|tier:T3 | sport×tier | 93 | 44.1% | -27.1% | -24.4% | -29.1% | exclude | — | — |
| hockey | sport | 1621 | 61.4% | -8.4% | -8.1% | -8.8% | exclude | — | — |
| hockey|1.0-1.4 | sport×band | 417 | 69.5% | -10.0% | -8.6% | -12.4% | exclude | — | — |
| hockey|1.0-1.4|away | sport×band×side | 166 | 65.1% | -15.3% | -16.5% | -13.2% | exclude | — | — |
| hockey|1.0-1.4|home | sport×band×side | 251 | 72.5% | -6.5% | -3.5% | -11.8% | exclude | — | — |
| hockey|1.4-1.6 | sport×band | 594 | 61.1% | -10.0% | -8.3% | -11.4% | exclude | — | — |
| hockey|1.4-1.6|away | sport×band×side | 237 | 56.5% | -16.7% | -14.8% | -18.2% | exclude | — | — |
| hockey|1.4-1.6|home | sport×band×side | 357 | 64.1% | -5.6% | -4.2% | -6.8% | exclude | — | — |
| hockey|1.6-1.8 | sport×band | 521 | 57.2% | -5.1% | -4.4% | -5.7% | exclude | — | — |
| hockey|1.6-1.8|away | sport×band×side | 245 | 57.6% | -4.5% | -4.3% | -4.7% | exclude | — | — |
| hockey|1.6-1.8|home | sport×band×side | 276 | 56.9% | -5.5% | -4.4% | -6.6% | exclude | — | — |
| hockey|1.8-2.0 | sport×band | 84 | 47.6% | -14.6% | -25.0% | -3.7% | exclude | — | — |
| hockey|grade:A | sport×grade | 250 | 68.4% | +3.5% | -1.0% | +5.4% | exclude | — | — |
| hockey|grade:B | sport×grade | 740 | 61.8% | -8.4% | -7.3% | -9.4% | exclude | — | — |
| hockey|grade:C | sport×grade | 631 | 58.2% | -13.2% | -10.0% | -19.3% | exclude | — | — |
| hockey|tier:T1 | sport×tier | 122 | 61.5% | -4.2% | +1.2% | -14.7% | exclude | — | — |
| hockey|tier:T2 | sport×tier | 1380 | 62.0% | -8.0% | -7.6% | -8.4% | exclude | — | — |
| hockey|tier:T3 | sport×tier | 119 | 54.6% | -17.7% | -31.4% | -9.1% | exclude | — | — |
| rugby | sport | 50 | 68.0% | -3.3% | -7.8% | +3.0% | exclude | — | — |
| tennis | sport | 780 | 59.6% | -9.8% | -11.6% | -6.5% | exclude | — | — |
| tennis|1.0-1.4 | sport×band | 101 | 68.3% | -8.2% | -11.9% | -2.6% | exclude | — | — |
| tennis|1.0-1.4|home | sport×band×side | 63 | 61.9% | -17.0% | -25.6% | -5.6% | exclude | — | — |
| tennis|1.4-1.6 | sport×band | 367 | 62.1% | -9.7% | -9.6% | -9.8% | exclude | — | — |
| tennis|1.4-1.6|away | sport×band×side | 164 | 61.0% | -11.5% | -15.1% | -5.9% | exclude | — | — |
| tennis|1.4-1.6|home | sport×band×side | 203 | 63.1% | -8.2% | -5.7% | -13.7% | exclude | — | — |
| tennis|1.6-1.8 | sport×band | 247 | 55.5% | -9.1% | -10.7% | -6.5% | exclude | — | — |
| tennis|1.6-1.8|away | sport×band×side | 96 | 57.3% | -6.2% | -9.8% | -0.7% | exclude | — | — |
| tennis|1.6-1.8|home | sport×band×side | 151 | 54.3% | -11.0% | -11.3% | -10.6% | exclude | — | — |
| tennis|1.8-2.0 | sport×band | 65 | 47.7% | -14.9% | -25.5% | +5.7% | exclude | — | — |
| tennis|grade:A | sport×grade | 102 | 61.8% | -3.0% | -9.7% | +2.9% | exclude | — | — |
| tennis|grade:B | sport×grade | 263 | 64.6% | -3.0% | -1.2% | -5.1% | exclude | — | — |
| tennis|grade:C | sport×grade | 415 | 55.9% | -15.7% | -16.7% | -12.8% | exclude | — | — |
| tennis|tier:T2 | sport×tier | 199 | 53.3% | -19.4% | -26.3% | -12.7% | exclude | — | — |
| tennis|tier:T? | sport×tier | 541 | 61.0% | -7.7% | -8.7% | -5.3% | exclude | — | — |
| volleyball | sport | 423 | 68.1% | +0.5% | +4.2% | -0.8% | exclude | — | — |
| volleyball|1.0-1.4 | sport×band | 127 | 74.8% | -1.7% | -1.4% | -1.8% | exclude | — | — |
| volleyball|1.0-1.4|away | sport×band×side | 57 | 70.2% | -7.8% | +2.4% | -12.5% | exclude | — | — |
| volleyball|1.0-1.4|home | sport×band×side | 70 | 78.6% | +3.3% | -4.6% | +6.9% | exclude | — | — |
| volleyball|1.4-1.6 | sport×band | 170 | 62.9% | -8.7% | +13.1% | -14.9% | exclude | — | — |
| volleyball|1.4-1.6|away | sport×band×side | 73 | 52.1% | -23.9% | -15.8% | -25.5% | exclude | — | — |
| volleyball|1.4-1.6|home | sport×band×side | 97 | 71.1% | +2.8% | +26.4% | -5.8% | exclude | — | — |
| volleyball|1.6-1.8 | sport×band | 89 | 68.5% | +12.8% | -5.9% | +17.8% | exclude | — | — |
| volleyball|1.6-1.8|home | sport×band×side | 63 | 66.7% | +9.3% | +2.0% | +11.8% | allow | 0.667 | 1.6 |
| volleyball|grade:A | sport×grade | 58 | 70.7% | +2.7% | +6.2% | +2.2% | allow | 0.706 | 1.44 |
| volleyball|grade:B | sport×grade | 206 | 67.5% | -1.3% | +3.4% | -2.7% | exclude | — | — |
| volleyball|grade:C | sport×grade | 159 | 67.9% | +1.9% | +4.7% | +0.7% | allow | 0.679 | 1.5 |
| volleyball|tier:T2 | sport×tier | 251 | 69.3% | +2.7% | +1.7% | +3.0% | allow | 0.693 | 1.47 |
| volleyball|tier:T3 | sport×tier | 172 | 66.3% | -2.9% | +6.2% | -7.5% | exclude | — | — |

## Context (not used for decisions)

Livesport-era qualified graded rows up to tuning.end (older engine, grade semantics differ):

| sport | n | hit | ROI −5% |
|---|---|---|---|
| baseball | 584 | 58.6% | +6.9% |
| basketball | 5274 | 62.3% | +0.5% |
| football | 16699 | 41.8% | -6.3% |
| handball | 1138 | 67.0% | +5.0% |
| hockey | 2654 | 61.9% | -4.8% |
| tennis | 1436 | 60.5% | -8.1% |
| volleyball | 1515 | 70.2% | -3.7% |

Supabase cross-check (settled predictions in tuning window): {'skipped': 'SUPABASE_URL / key not set'}
