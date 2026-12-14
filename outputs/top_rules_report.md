# TOP rules – holdout report

Generated 2026-12-14T18:59:31Z. Tuning 2026-09-12..2026-11-27 (n=8629, halves split at 2026-11-04); holdout 2026-11-28..2026-12-14 (17 days). The learner never reads holdout rows. Flat 1u, draw = loss, ROI −5% = profit × 0.95; hockey/basketball/baseball 3-way quotes re-priced to the 2-way equivalent ("2-way"); "as stored" = published prices. Max DD in units at −5%. CI = bootstrap 95% (1000×) of ROI −5%.

Segment decisions: {'exclude': 93, 'inherit': 53, 'allow': 4}

## Gate in use by TOP

Mode: **shadow**. The learned rules are enforced automatically only when a rebuild keeps >= 3 TOP picks/day on the holdout with ROI −5% > +0% (TOP replay after rules + floor). Otherwise TOP applies the safe gate (tennis and basketball priced below 1.80 excluded, everything else as evaluate()) and each pick records the learned decision (`learnedDecision`, `learnedSegment`).

This build: enforce = False; holdout TOP replay after rules: 0 picks, 0.0/day, ROI -5% n/a (needs >= 3/day and > +0%).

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
| before | 3012 | 177.2 | 57.8% | -4.1% | -6.0% | -9.1 .. -3.0 | 193.19 |
| after (rules + floor) | 0 | 0.0 | — | — | — | — | 0.0 |
| as applied (shadow) | 2337 | 137.5 | 55.0% | -5.7% | -7.7% | -11.0 .. -4.2 | 191.92 |

| sport | before n | before hit | before ROI raw | before ROI −5% | after n | after hit | after ROI raw | after ROI −5% |
|---|---|---|---|---|---|---|---|---|
| baseball | 22 | 54.5% | -11.1% | -12.9% | 0 | — | — | — |
| basketball | 673 | 66.9% | +2.7% | +0.9% | 0 | — | — | — |
| football | 1380 | 50.8% | -6.6% | -8.7% | 0 | — | — | — |
| handball | 116 | 55.2% | -7.7% | -9.6% | 0 | — | — | — |
| hockey | 488 | 61.1% | -7.3% | -8.8% | 0 | — | — | — |
| rugby | 19 | 63.2% | -6.6% | -8.2% | 0 | — | — | — |
| tennis | 85 | 63.5% | -1.2% | -2.9% | 0 | — | — | — |
| volleyball | 229 | 65.5% | -1.1% | -2.8% | 0 | — | — | — |

### as stored

| set | n | picks/day | hit | ROI raw | ROI −5% | CI ROI −5% | max DD |
|---|---|---|---|---|---|---|---|
| before | 3012 | 177.2 | 57.8% | -0.1% | -2.2% | — | 87.24 |
| after (rules + floor) | 0 | 0.0 | — | — | — | — | 0.0 |

| sport | before n | before hit | before ROI raw | before ROI −5% | after n | after hit | after ROI raw | after ROI −5% |
|---|---|---|---|---|---|---|---|---|
| baseball | 22 | 54.5% | -6.5% | -8.5% | 0 | — | — | — |
| basketball | 673 | 66.9% | +2.7% | +0.9% | 0 | — | — | — |
| football | 1380 | 50.8% | -6.6% | -8.7% | 0 | — | — | — |
| handball | 116 | 55.2% | -7.7% | -9.6% | 0 | — | — | — |
| hockey | 488 | 61.1% | +17.6% | +14.8% | 0 | — | — | — |
| rugby | 19 | 63.2% | -6.6% | -8.2% | 0 | — | — | — |
| tennis | 85 | 63.5% | -1.2% | -2.9% | 0 | — | — | — |
| volleyball | 229 | 65.5% | -1.1% | -2.8% | 0 | — | — | — |

## TOP replay (current evaluate())

### 2-way prices

| set | n | picks/day | hit | ROI raw | ROI −5% | CI ROI −5% | max DD |
|---|---|---|---|---|---|---|---|
| before | 445 | 26.2 | 79.3% | +23.1% | +20.9% | +14.9 .. +27.0 | 10.75 |
| after (rules + floor) | 0 | 0.0 | — | — | — | — | 0.0 |
| as applied (shadow) | 265 | 15.6 | 73.6% | +17.7% | +15.5% | +5.7 .. +24.1 | 9.84 |

| sport | before n | before hit | before ROI raw | before ROI −5% | after n | after hit | after ROI raw | after ROI −5% |
|---|---|---|---|---|---|---|---|---|
| baseball | 7 | 71.4% | +7.5% | +5.7% | 0 | — | — | — |
| basketball | 168 | 87.5% | +32.8% | +30.5% | 0 | — | — | — |
| football | 59 | 42.4% | -9.3% | -11.7% | 0 | — | — | — |
| handball | 19 | 84.2% | +37.3% | +34.7% | 0 | — | — | — |
| hockey | 98 | 82.7% | +22.2% | +20.2% | 0 | — | — | — |
| rugby | 2 | 100.0% | +41.4% | +39.3% | 0 | — | — | — |
| tennis | 26 | 88.5% | +35.9% | +33.6% | 0 | — | — | — |
| volleyball | 66 | 81.8% | +21.0% | +19.0% | 0 | — | — | — |

### as stored

| set | n | picks/day | hit | ROI raw | ROI −5% | CI ROI −5% | max DD |
|---|---|---|---|---|---|---|---|
| before | 445 | 26.2 | 79.3% | +30.2% | +27.7% | — | 9.38 |
| after (rules + floor) | 0 | 0.0 | — | — | — | — | 0.0 |

| sport | before n | before hit | before ROI raw | before ROI −5% | after n | after hit | after ROI raw | after ROI −5% |
|---|---|---|---|---|---|---|---|---|
| baseball | 7 | 71.4% | +12.3% | +10.3% | 0 | — | — | — |
| basketball | 168 | 87.5% | +32.8% | +30.5% | 0 | — | — | — |
| football | 59 | 42.4% | -9.3% | -11.7% | 0 | — | — | — |
| handball | 19 | 84.2% | +37.3% | +34.7% | 0 | — | — | — |
| hockey | 98 | 82.7% | +54.1% | +50.5% | 0 | — | — | — |
| rugby | 2 | 100.0% | +41.4% | +39.3% | 0 | — | — | — |
| tennis | 26 | 88.5% | +35.9% | +33.6% | 0 | — | — | — |
| volleyball | 66 | 81.8% | +21.0% | +19.0% | 0 | — | — | — |

## Published TOP files in the holdout window

175 published (not withdrawn), 106 joined to settled holdout rows.

| set | n | picks/day | hit | ROI raw | ROI −5% | CI ROI −5% | max DD |
|---|---|---|---|---|---|---|---|
| as stored | 106 | 6.2 | 59.4% | +7.9% | +5.5% | — | 9.34 |
| 2-way | 106 | 6.2 | 59.4% | -1.7% | -3.7% | — | 10.46 |

## Rules (tuning window, non-inherit segments)

| segment | level | n | hit | ROI −5% | H1 | H2 | decision | pCal | floor |
|---|---|---|---|---|---|---|---|---|---|
| baseball | sport | 123 | 60.2% | -10.1% | -9.4% | -17.4% | exclude | — | — |
| baseball|1.4-1.6 | sport×band | 54 | 55.6% | -17.8% | -16.0% | -48.6% | exclude | — | — |
| baseball|grade:B | sport×grade | 59 | 57.6% | -14.9% | -11.1% | -47.8% | exclude | — | — |
| baseball|tier:T1 | sport×tier | 87 | 60.9% | -11.4% | -11.9% | +32.5% | exclude | — | — |
| basketball | sport | 1458 | 62.7% | -5.1% | -1.8% | -7.8% | exclude | — | — |
| basketball|1.0-1.4 | sport×band | 256 | 72.7% | -3.4% | -2.0% | -4.8% | exclude | — | — |
| basketball|1.0-1.4|away | sport×band×side | 86 | 67.4% | -10.1% | -4.2% | -18.4% | exclude | — | — |
| basketball|1.0-1.4|home | sport×band×side | 170 | 75.3% | -0.0% | -0.5% | +0.3% | exclude | — | — |
| basketball|1.4-1.6 | sport×band | 624 | 64.7% | -5.7% | -6.6% | -4.9% | exclude | — | — |
| basketball|1.4-1.6|away | sport×band×side | 236 | 60.2% | -12.5% | -13.8% | -11.1% | exclude | — | — |
| basketball|1.4-1.6|home | sport×band×side | 388 | 67.5% | -1.5% | -0.8% | -2.0% | exclude | — | — |
| basketball|1.6-1.8 | sport×band | 382 | 58.1% | -4.8% | +3.2% | -11.4% | exclude | — | — |
| basketball|1.6-1.8|away | sport×band×side | 172 | 58.7% | -3.7% | +12.9% | -15.2% | exclude | — | — |
| basketball|1.6-1.8|home | sport×band×side | 210 | 57.6% | -5.7% | -3.4% | -7.8% | exclude | — | — |
| basketball|1.8-2.0 | sport×band | 196 | 52.0% | -5.9% | +4.2% | -14.0% | exclude | — | — |
| basketball|1.8-2.0|away | sport×band×side | 72 | 50.0% | -10.0% | +8.1% | -22.9% | exclude | — | — |
| basketball|1.8-2.0|home | sport×band×side | 124 | 53.2% | -3.6% | +2.2% | -8.4% | exclude | — | — |
| basketball|grade:A | sport×grade | 162 | 63.0% | -2.5% | +0.9% | -3.5% | exclude | — | — |
| basketball|grade:B | sport×grade | 635 | 63.0% | -5.2% | -0.1% | -9.0% | exclude | — | — |
| basketball|grade:C | sport×grade | 661 | 62.3% | -5.6% | -3.3% | -8.2% | exclude | — | — |
| basketball|tier:T1 | sport×tier | 103 | 63.1% | -3.7% | -22.5% | +6.4% | exclude | — | — |
| basketball|tier:T2 | sport×tier | 1154 | 61.3% | -7.2% | -2.5% | -11.2% | exclude | — | — |
| basketball|tier:T3 | sport×tier | 201 | 70.6% | +6.7% | +9.0% | +4.2% | allow | 0.706 | 1.44 |
| football | sport | 4269 | 52.4% | -5.1% | -3.1% | -6.7% | exclude | — | — |
| football|1.4-1.6 | sport×band | 602 | 64.0% | -3.3% | -0.7% | -5.3% | exclude | — | — |
| football|1.4-1.6|away | sport×band×side | 218 | 67.4% | +1.8% | +2.7% | +1.1% | allow | 0.674 | 1.51 |
| football|1.4-1.6|home | sport×band×side | 384 | 62.0% | -6.2% | -2.9% | -8.6% | exclude | — | — |
| football|1.6-1.8 | sport×band | 1208 | 56.2% | -7.1% | -8.2% | -6.1% | exclude | — | — |
| football|1.6-1.8|away | sport×band×side | 442 | 59.0% | -2.4% | -0.0% | -4.5% | exclude | — | — |
| football|1.6-1.8|home | sport×band×side | 766 | 54.6% | -9.8% | -12.9% | -7.0% | exclude | — | — |
| football|1.8-2.0 | sport×band | 914 | 53.4% | -2.0% | -0.4% | -3.3% | exclude | — | — |
| football|1.8-2.0|away | sport×band×side | 407 | 55.3% | +1.5% | +6.9% | -2.6% | exclude | — | — |
| football|1.8-2.0|home | sport×band×side | 507 | 51.9% | -4.8% | -6.0% | -3.8% | exclude | — | — |
| football|2.0-2.5 | sport×band | 1450 | 45.2% | -5.0% | -1.3% | -8.2% | exclude | — | — |
| football|2.0-2.5|away | sport×band×side | 722 | 44.6% | -5.9% | -4.5% | -7.1% | exclude | — | — |
| football|2.0-2.5|home | sport×band×side | 728 | 45.7% | -4.2% | +1.9% | -9.4% | exclude | — | — |
| football|2.5+ | sport×band | 95 | 31.6% | -22.2% | -5.9% | -35.0% | exclude | — | — |
| football|2.5+|away | sport×band×side | 58 | 29.3% | -27.3% | -5.0% | -39.9% | exclude | — | — |
| football|grade:A | sport×grade | 133 | 53.4% | -6.0% | -0.6% | -10.6% | exclude | — | — |
| football|grade:B | sport×grade | 1391 | 54.8% | -1.9% | +4.6% | -6.3% | exclude | — | — |
| football|grade:C | sport×grade | 2745 | 51.1% | -6.7% | -6.5% | -6.8% | exclude | — | — |
| football|tier:T1 | sport×tier | 528 | 50.0% | -9.9% | -13.1% | -7.2% | exclude | — | — |
| football|tier:T2 | sport×tier | 2837 | 53.4% | -3.4% | -0.1% | -6.2% | exclude | — | — |
| football|tier:T3 | sport×tier | 904 | 50.8% | -7.6% | -7.0% | -8.1% | exclude | — | — |
| handball | sport | 287 | 55.7% | -8.4% | -0.9% | -16.3% | exclude | — | — |
| handball|1.4-1.6 | sport×band | 71 | 57.7% | -13.7% | -2.6% | -28.0% | exclude | — | — |
| handball|1.6-1.8 | sport×band | 132 | 58.3% | -5.0% | +8.4% | -19.7% | exclude | — | — |
| handball|1.6-1.8|home | sport×band×side | 89 | 59.6% | -2.6% | +8.9% | -12.8% | exclude | — | — |
| handball|1.8-2.0 | sport×band | 79 | 51.9% | -6.1% | -14.7% | +0.4% | exclude | — | — |
| handball|grade:B | sport×grade | 119 | 60.5% | -1.3% | +14.2% | -16.0% | exclude | — | — |
| handball|grade:C | sport×grade | 138 | 50.7% | -15.9% | -8.9% | -25.3% | exclude | — | — |
| handball|tier:T2 | sport×tier | 200 | 61.0% | +0.1% | +6.5% | -8.1% | exclude | — | — |
| handball|tier:T3 | sport×tier | 87 | 43.7% | -28.0% | -25.2% | -29.8% | exclude | — | — |
| hockey | sport | 1385 | 61.1% | -8.9% | -7.9% | -10.3% | exclude | — | — |
| hockey|1.0-1.4 | sport×band | 349 | 70.8% | -8.3% | -8.9% | -6.8% | exclude | — | — |
| hockey|1.0-1.4|away | sport×band×side | 135 | 66.7% | -13.3% | -17.0% | -1.3% | exclude | — | — |
| hockey|1.0-1.4|home | sport×band×side | 214 | 73.4% | -5.2% | -3.5% | -9.8% | exclude | — | — |
| hockey|1.4-1.6 | sport×band | 507 | 60.7% | -10.4% | -8.2% | -13.0% | exclude | — | — |
| hockey|1.4-1.6|away | sport×band×side | 197 | 55.8% | -17.5% | -15.4% | -19.9% | exclude | — | — |
| hockey|1.4-1.6|home | sport×band×side | 310 | 63.9% | -6.0% | -3.6% | -8.7% | exclude | — | — |
| hockey|1.6-1.8 | sport×band | 452 | 56.6% | -6.0% | -3.7% | -8.8% | exclude | — | — |
| hockey|1.6-1.8|away | sport×band×side | 214 | 57.5% | -4.5% | -1.6% | -8.0% | exclude | — | — |
| hockey|1.6-1.8|home | sport×band×side | 238 | 55.9% | -7.4% | -5.5% | -9.6% | exclude | — | — |
| hockey|1.8-2.0 | sport×band | 77 | 45.5% | -18.4% | -25.7% | -10.0% | exclude | — | — |
| hockey|grade:A | sport×grade | 190 | 65.3% | -0.8% | -2.0% | -0.0% | exclude | — | — |
| hockey|grade:B | sport×grade | 620 | 61.6% | -8.4% | -7.2% | -9.8% | exclude | — | — |
| hockey|grade:C | sport×grade | 575 | 59.1% | -12.1% | -9.6% | -18.7% | exclude | — | — |
| hockey|tier:T1 | sport×tier | 112 | 60.7% | -5.3% | +1.0% | -19.2% | exclude | — | — |
| hockey|tier:T2 | sport×tier | 1183 | 61.8% | -8.2% | -7.4% | -9.4% | exclude | — | — |
| hockey|tier:T3 | sport×tier | 90 | 52.2% | -22.6% | -31.4% | -13.5% | exclude | — | — |
| rugby | sport | 42 | 64.3% | -8.8% | -6.1% | -13.6% | exclude | — | — |
| tennis | sport | 734 | 59.4% | -10.2% | -11.6% | -7.9% | exclude | — | — |
| tennis|1.0-1.4 | sport×band | 92 | 69.6% | -6.5% | -13.4% | +5.8% | exclude | — | — |
| tennis|1.0-1.4|home | sport×band×side | 56 | 62.5% | -16.2% | -27.3% | +2.3% | exclude | — | — |
| tennis|1.4-1.6 | sport×band | 352 | 61.9% | -10.0% | -9.4% | -10.8% | exclude | — | — |
| tennis|1.4-1.6|away | sport×band×side | 156 | 60.3% | -12.5% | -14.0% | -10.8% | exclude | — | — |
| tennis|1.4-1.6|home | sport×band×side | 196 | 63.3% | -7.9% | -6.4% | -10.9% | exclude | — | — |
| tennis|1.6-1.8 | sport×band | 230 | 54.3% | -11.0% | -10.5% | -11.8% | exclude | — | — |
| tennis|1.6-1.8|away | sport×band×side | 89 | 55.1% | -10.0% | -12.2% | -6.8% | exclude | — | — |
| tennis|1.6-1.8|home | sport×band×side | 141 | 53.9% | -11.7% | -9.4% | -15.1% | exclude | — | — |
| tennis|1.8-2.0 | sport×band | 60 | 48.3% | -13.8% | -24.3% | +7.2% | exclude | — | — |
| tennis|grade:A | sport×grade | 97 | 60.8% | -4.2% | -9.6% | -0.3% | exclude | — | — |
| tennis|grade:B | sport×grade | 242 | 64.5% | -3.4% | -1.1% | -5.8% | exclude | — | — |
| tennis|grade:C | sport×grade | 395 | 55.9% | -15.8% | -16.3% | -14.2% | exclude | — | — |
| tennis|tier:T2 | sport×tier | 170 | 51.2% | -23.3% | -20.5% | -26.0% | exclude | — | — |
| tennis|tier:T? | sport×tier | 525 | 61.1% | -7.4% | -10.0% | -2.4% | exclude | — | — |
| volleyball | sport | 331 | 68.9% | +1.3% | +1.2% | +1.3% | allow | 0.688 | 1.48 |
| volleyball|1.0-1.4 | sport×band | 105 | 73.3% | -3.5% | -2.3% | -4.1% | exclude | — | — |
| volleyball|1.0-1.4|home | sport×band×side | 60 | 76.7% | +0.8% | -10.3% | +6.0% | exclude | — | — |
| volleyball|1.4-1.6 | sport×band | 133 | 66.2% | -3.8% | +8.3% | -7.8% | exclude | — | — |
| volleyball|1.4-1.6|away | sport×band×side | 57 | 52.6% | -22.7% | -15.8% | -24.5% | exclude | — | — |
| volleyball|1.4-1.6|home | sport×band×side | 76 | 76.3% | +10.4% | +22.1% | +5.9% | allow | 0.761 | 1.4 |
| volleyball|1.6-1.8 | sport×band | 66 | 66.7% | +9.6% | -5.9% | +15.8% | exclude | — | — |
| volleyball|grade:B | sport×grade | 159 | 67.3% | -2.1% | +2.5% | -3.7% | exclude | — | — |
| volleyball|grade:C | sport×grade | 127 | 71.7% | +7.0% | -0.1% | +10.6% | exclude | — | — |
| volleyball|tier:T2 | sport×tier | 185 | 70.8% | +4.4% | -4.0% | +6.6% | exclude | — | — |
| volleyball|tier:T3 | sport×tier | 146 | 66.4% | -2.5% | +5.1% | -6.9% | exclude | — | — |

## Context (not used for decisions)

Livesport-era qualified graded rows up to tuning.end (older engine, grade semantics differ):

| sport | n | hit | ROI −5% |
|---|---|---|---|
| baseball | 578 | 58.1% | +6.1% |
| basketball | 4940 | 62.4% | -0.0% |
| football | 16041 | 41.6% | -6.5% |
| handball | 1076 | 66.7% | +4.3% |
| hockey | 2435 | 61.2% | -5.3% |
| tennis | 1412 | 60.8% | -7.6% |
| volleyball | 1340 | 70.3% | -4.3% |

Supabase cross-check (settled predictions in tuning window): {'skipped': 'SUPABASE_URL / key not set'}
