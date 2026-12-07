# TOP rules – holdout report

Generated 2026-12-07T13:08:07Z. Tuning 2026-09-12..2026-11-20 (n=7164, halves split at 2026-10-31); holdout 2026-11-21..2026-12-06 (16 days). The learner never reads holdout rows. Flat 1u, draw = loss, ROI −5% = profit × 0.95; hockey/basketball/baseball 3-way quotes re-priced to the 2-way equivalent ("2-way"); "as stored" = published prices. Max DD in units at −5%. CI = bootstrap 95% (1000×) of ROI −5%.

Segment decisions: {'exclude': 83, 'inherit': 58, 'allow': 8}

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
| before | 3357 | 209.8 | 56.0% | -6.2% | -8.1% | -10.7 .. -5.3 | 284.86 |
| after (rules + floor) | 0 | 0.0 | — | — | — | — | 0.0 |
| as applied (shadow) | 2714 | 169.6 | 53.9% | -7.0% | -8.9% | -12.2 .. -5.7 | 250.88 |

| sport | before n | before hit | before ROI raw | before ROI −5% | after n | after hit | after ROI raw | after ROI −5% |
|---|---|---|---|---|---|---|---|---|
| baseball | 16 | 37.5% | -39.2% | -40.3% | 0 | — | — | — |
| basketball | 621 | 63.8% | -2.0% | -3.7% | 0 | — | — | — |
| football | 1675 | 51.0% | -6.1% | -8.3% | 0 | — | — | — |
| handball | 100 | 52.0% | -12.4% | -14.1% | 0 | — | — | — |
| hockey | 564 | 58.3% | -11.2% | -12.7% | 0 | — | — | — |
| rugby | 20 | 70.0% | +4.7% | +3.0% | 0 | — | — | — |
| tennis | 119 | 61.3% | -5.8% | -7.4% | 0 | — | — | — |
| volleyball | 242 | 64.9% | -1.8% | -3.5% | 0 | — | — | — |

### as stored

| set | n | picks/day | hit | ROI raw | ROI −5% | CI ROI −5% | max DD |
|---|---|---|---|---|---|---|---|
| before | 3357 | 209.8 | 56.0% | -2.2% | -4.3% | — | 170.16 |
| after (rules + floor) | 0 | 0.0 | — | — | — | — | 0.0 |

| sport | before n | before hit | before ROI raw | before ROI −5% | after n | after hit | after ROI raw | after ROI −5% |
|---|---|---|---|---|---|---|---|---|
| baseball | 16 | 37.5% | -35.2% | -36.6% | 0 | — | — | — |
| basketball | 621 | 63.8% | -2.0% | -3.7% | 0 | — | — | — |
| football | 1675 | 51.0% | -6.1% | -8.3% | 0 | — | — | — |
| handball | 100 | 52.0% | -12.4% | -14.1% | 0 | — | — | — |
| hockey | 564 | 58.3% | +12.3% | +9.6% | 0 | — | — | — |
| rugby | 20 | 70.0% | +4.7% | +3.0% | 0 | — | — | — |
| tennis | 119 | 61.3% | -5.8% | -7.4% | 0 | — | — | — |
| volleyball | 242 | 64.9% | -1.8% | -3.5% | 0 | — | — | — |

## TOP replay (current evaluate())

### 2-way prices

| set | n | picks/day | hit | ROI raw | ROI −5% | CI ROI −5% | max DD |
|---|---|---|---|---|---|---|---|
| before | 440 | 27.5 | 70.5% | +10.0% | +8.0% | +1.9 .. +14.9 | 25.5 |
| after (rules + floor) | 0 | 0.0 | — | — | — | — | 0.0 |
| as applied (shadow) | 261 | 16.3 | 66.3% | +6.7% | +4.6% | -5.3 .. +14.3 | 23.01 |

| sport | before n | before hit | before ROI raw | before ROI −5% | after n | after hit | after ROI raw | after ROI −5% |
|---|---|---|---|---|---|---|---|---|
| baseball | 3 | 33.3% | -53.5% | -54.2% | 0 | — | — | — |
| basketball | 157 | 74.5% | +13.5% | +11.6% | 0 | — | — | — |
| football | 65 | 40.0% | -15.9% | -18.1% | 0 | — | — | — |
| handball | 14 | 57.1% | -7.1% | -8.9% | 0 | — | — | — |
| hockey | 109 | 78.0% | +16.3% | +14.3% | 0 | — | — | — |
| rugby | 3 | 100.0% | +54.3% | +51.6% | 0 | — | — | — |
| tennis | 40 | 80.0% | +24.0% | +21.8% | 0 | — | — | — |
| volleyball | 49 | 77.6% | +13.7% | +11.9% | 0 | — | — | — |

### as stored

| set | n | picks/day | hit | ROI raw | ROI −5% | CI ROI −5% | max DD |
|---|---|---|---|---|---|---|---|
| before | 440 | 27.5 | 70.5% | +17.5% | +15.2% | — | 13.54 |
| after (rules + floor) | 0 | 0.0 | — | — | — | — | 0.0 |

| sport | before n | before hit | before ROI raw | before ROI −5% | after n | after hit | after ROI raw | after ROI −5% |
|---|---|---|---|---|---|---|---|---|
| baseball | 3 | 33.3% | -48.3% | -49.2% | 0 | — | — | — |
| basketball | 157 | 74.5% | +13.5% | +11.6% | 0 | — | — | — |
| football | 65 | 40.0% | -15.9% | -18.1% | 0 | — | — | — |
| handball | 14 | 57.1% | -7.1% | -8.9% | 0 | — | — | — |
| hockey | 109 | 78.0% | +46.6% | +43.2% | 0 | — | — | — |
| rugby | 3 | 100.0% | +54.3% | +51.6% | 0 | — | — | — |
| tennis | 40 | 80.0% | +24.0% | +21.8% | 0 | — | — | — |
| volleyball | 49 | 77.6% | +13.7% | +11.9% | 0 | — | — | — |

## Published TOP files in the holdout window

216 published (not withdrawn), 193 joined to settled holdout rows.

| set | n | picks/day | hit | ROI raw | ROI −5% | CI ROI −5% | max DD |
|---|---|---|---|---|---|---|---|
| as stored | 193 | 12.1 | 58.0% | +6.5% | +4.1% | — | 12.11 |
| 2-way | 193 | 12.1 | 58.0% | -4.3% | -6.2% | — | 22.8 |

## Rules (tuning window, non-inherit segments)

| segment | level | n | hit | ROI −5% | H1 | H2 | decision | pCal | floor |
|---|---|---|---|---|---|---|---|---|---|
| baseball | sport | 120 | 60.8% | -9.1% | -9.8% | -1.4% | exclude | — | — |
| baseball|1.4-1.6 | sport×band | 53 | 54.7% | -19.2% | -16.0% | -100.0% | exclude | — | — |
| baseball|grade:B | sport×grade | 56 | 58.9% | -13.0% | -11.1% | -47.0% | exclude | — | — |
| baseball|tier:T1 | sport×tier | 87 | 60.9% | -11.4% | -12.4% | +32.4% | exclude | — | — |
| basketball | sport | 1205 | 63.1% | -4.5% | -1.9% | -7.2% | exclude | — | — |
| basketball|1.0-1.4 | sport×band | 216 | 74.5% | -0.8% | +1.0% | -2.7% | exclude | — | — |
| basketball|1.0-1.4|away | sport×band×side | 75 | 70.7% | -5.7% | +1.2% | -16.7% | exclude | — | — |
| basketball|1.0-1.4|home | sport×band×side | 141 | 76.6% | +1.9% | +0.9% | +2.7% | allow | 0.766 | 1.33 |
| basketball|1.4-1.6 | sport×band | 513 | 63.9% | -6.8% | -6.3% | -7.4% | exclude | — | — |
| basketball|1.4-1.6|away | sport×band×side | 205 | 58.5% | -14.9% | -14.8% | -14.9% | exclude | — | — |
| basketball|1.4-1.6|home | sport×band×side | 308 | 67.5% | -1.5% | +0.6% | -3.4% | exclude | — | — |
| basketball|1.6-1.8 | sport×band | 323 | 58.5% | -4.2% | +3.0% | -10.5% | exclude | — | — |
| basketball|1.6-1.8|away | sport×band×side | 148 | 60.1% | -1.4% | +9.7% | -9.0% | exclude | — | — |
| basketball|1.6-1.8|home | sport×band×side | 175 | 57.1% | -6.5% | -1.4% | -12.1% | exclude | — | — |
| basketball|1.8-2.0 | sport×band | 153 | 53.6% | -2.9% | -0.8% | -5.1% | exclude | — | — |
| basketball|1.8-2.0|away | sport×band×side | 58 | 51.7% | -6.7% | +1.1% | -12.6% | exclude | — | — |
| basketball|1.8-2.0|home | sport×band×side | 95 | 54.7% | -0.6% | -1.7% | +0.7% | exclude | — | — |
| basketball|grade:A | sport×grade | 117 | 65.0% | +0.4% | -1.2% | +0.9% | exclude | — | — |
| basketball|grade:B | sport×grade | 526 | 62.9% | -5.2% | +1.3% | -10.6% | exclude | — | — |
| basketball|grade:C | sport×grade | 562 | 62.8% | -5.0% | -4.3% | -6.0% | exclude | — | — |
| basketball|tier:T1 | sport×tier | 85 | 64.7% | -1.0% | -20.2% | +9.0% | exclude | — | — |
| basketball|tier:T2 | sport×tier | 968 | 61.3% | -7.2% | -3.2% | -11.3% | exclude | — | — |
| basketball|tier:T3 | sport×tier | 152 | 73.7% | +10.7% | +10.7% | +10.7% | allow | 0.735 | 1.38 |
| football | sport | 3479 | 52.5% | -4.6% | -4.9% | -4.5% | exclude | — | — |
| football|1.4-1.6 | sport×band | 482 | 63.9% | -3.3% | -0.4% | -5.0% | exclude | — | — |
| football|1.4-1.6|away | sport×band×side | 171 | 67.8% | +2.5% | +2.2% | +2.7% | allow | 0.678 | 1.51 |
| football|1.4-1.6|home | sport×band×side | 311 | 61.7% | -6.6% | -2.2% | -8.7% | exclude | — | — |
| football|1.6-1.8 | sport×band | 992 | 55.7% | -7.8% | -8.6% | -7.4% | exclude | — | — |
| football|1.6-1.8|away | sport×band×side | 359 | 59.9% | -1.0% | +2.6% | -3.5% | exclude | — | — |
| football|1.6-1.8|home | sport×band×side | 633 | 53.4% | -11.7% | -16.4% | -9.3% | exclude | — | — |
| football|1.8-2.0 | sport×band | 737 | 54.0% | -0.8% | -2.3% | -0.1% | exclude | — | — |
| football|1.8-2.0|away | sport×band×side | 322 | 55.0% | +1.0% | -0.7% | +2.1% | exclude | — | — |
| football|1.8-2.0|home | sport×band×side | 415 | 53.3% | -2.3% | -3.9% | -1.6% | exclude | — | — |
| football|2.0-2.5 | sport×band | 1196 | 45.5% | -4.3% | -5.4% | -3.7% | exclude | — | — |
| football|2.0-2.5|away | sport×band×side | 592 | 44.9% | -5.1% | -8.4% | -3.1% | exclude | — | — |
| football|2.0-2.5|home | sport×band×side | 604 | 46.0% | -3.5% | -1.9% | -4.2% | exclude | — | — |
| football|2.5+ | sport×band | 72 | 34.7% | -14.3% | -3.7% | -19.2% | exclude | — | — |
| football|grade:A | sport×grade | 108 | 54.6% | -3.7% | -1.7% | -4.8% | exclude | — | — |
| football|grade:B | sport×grade | 1107 | 55.3% | -0.8% | -1.3% | -0.5% | exclude | — | — |
| football|grade:C | sport×grade | 2264 | 51.1% | -6.6% | -6.7% | -6.5% | exclude | — | — |
| football|tier:T1 | sport×tier | 409 | 49.4% | -11.2% | -18.8% | -6.6% | exclude | — | — |
| football|tier:T2 | sport×tier | 2308 | 53.4% | -3.1% | -3.2% | -3.1% | exclude | — | — |
| football|tier:T3 | sport×tier | 762 | 51.6% | -5.6% | -1.8% | -7.3% | exclude | — | — |
| handball | sport | 251 | 58.2% | -4.8% | +0.4% | -10.9% | exclude | — | — |
| handball|1.4-1.6 | sport×band | 64 | 60.9% | -8.7% | -0.1% | -22.1% | exclude | — | — |
| handball|1.6-1.8 | sport×band | 118 | 61.0% | -0.7% | +5.8% | -8.2% | exclude | — | — |
| handball|1.6-1.8|home | sport×band×side | 80 | 61.3% | +0.1% | +6.2% | -5.1% | exclude | — | — |
| handball|1.8-2.0 | sport×band | 64 | 53.1% | -3.9% | -6.4% | -1.6% | exclude | — | — |
| handball|grade:B | sport×grade | 105 | 63.8% | +4.2% | +18.8% | -10.7% | exclude | — | — |
| handball|grade:C | sport×grade | 120 | 52.5% | -13.5% | -8.4% | -21.9% | exclude | — | — |
| handball|tier:T2 | sport×tier | 173 | 64.2% | +4.9% | +6.0% | +3.1% | allow | 0.641 | 1.59 |
| handball|tier:T3 | sport×tier | 78 | 44.9% | -26.3% | -21.1% | -29.2% | exclude | — | — |
| hockey | sport | 1166 | 62.4% | -7.1% | -6.6% | -8.0% | exclude | — | — |
| hockey|1.0-1.4 | sport×band | 313 | 70.6% | -8.5% | -9.1% | -6.5% | exclude | — | — |
| hockey|1.0-1.4|away | sport×band×side | 124 | 65.3% | -15.2% | -18.6% | -1.3% | exclude | — | — |
| hockey|1.0-1.4|home | sport×band×side | 189 | 74.1% | -4.2% | -2.6% | -9.5% | exclude | — | — |
| hockey|1.4-1.6 | sport×band | 412 | 62.9% | -7.4% | -7.3% | -7.7% | exclude | — | — |
| hockey|1.4-1.6|away | sport×band×side | 161 | 56.5% | -16.6% | -14.0% | -20.6% | exclude | — | — |
| hockey|1.4-1.6|home | sport×band×side | 251 | 66.9% | -1.6% | -3.1% | +1.1% | exclude | — | — |
| hockey|1.6-1.8 | sport×band | 377 | 57.8% | -4.0% | -0.8% | -9.2% | exclude | — | — |
| hockey|1.6-1.8|away | sport×band×side | 178 | 57.3% | -4.8% | +0.5% | -12.7% | exclude | — | — |
| hockey|1.6-1.8|home | sport×band×side | 199 | 58.3% | -3.3% | -1.8% | -5.8% | exclude | — | — |
| hockey|1.8-2.0 | sport×band | 64 | 46.9% | -15.9% | -22.6% | -6.7% | exclude | — | — |
| hockey|grade:A | sport×grade | 144 | 67.4% | +2.3% | +0.1% | +4.2% | allow | 0.673 | 1.52 |
| hockey|grade:B | sport×grade | 507 | 63.1% | -6.5% | -6.1% | -7.0% | exclude | — | — |
| hockey|grade:C | sport×grade | 515 | 60.4% | -10.3% | -8.1% | -17.7% | exclude | — | — |
| hockey|tier:T1 | sport×tier | 98 | 63.3% | -1.5% | +5.1% | -21.9% | exclude | — | — |
| hockey|tier:T2 | sport×tier | 996 | 63.1% | -6.5% | -6.2% | -7.0% | exclude | — | — |
| hockey|tier:T3 | sport×tier | 72 | 52.8% | -23.1% | -31.4% | -8.6% | exclude | — | — |
| rugby | sport | 39 | 64.1% | -9.8% | -9.7% | -9.9% | exclude | — | — |
| tennis | sport | 679 | 59.1% | -10.6% | -12.2% | -8.5% | exclude | — | — |
| tennis|1.0-1.4 | sport×band | 83 | 67.5% | -9.3% | -16.0% | -0.1% | exclude | — | — |
| tennis|1.4-1.6 | sport×band | 327 | 61.8% | -10.1% | -6.5% | -14.5% | exclude | — | — |
| tennis|1.4-1.6|away | sport×band×side | 136 | 61.8% | -10.1% | -10.3% | -10.0% | exclude | — | — |
| tennis|1.4-1.6|home | sport×band×side | 191 | 61.8% | -10.1% | -4.1% | -18.1% | exclude | — | — |
| tennis|1.6-1.8 | sport×band | 208 | 54.8% | -10.4% | -14.7% | -5.5% | exclude | — | — |
| tennis|1.6-1.8|away | sport×band×side | 82 | 56.1% | -8.4% | -13.0% | -2.9% | exclude | — | — |
| tennis|1.6-1.8|home | sport×band×side | 126 | 54.0% | -11.7% | -15.8% | -7.2% | exclude | — | — |
| tennis|1.8-2.0 | sport×band | 61 | 47.5% | -15.2% | -27.7% | +4.1% | exclude | — | — |
| tennis|grade:A | sport×grade | 88 | 56.8% | -11.2% | -13.8% | -9.7% | exclude | — | — |
| tennis|grade:B | sport×grade | 212 | 64.2% | -3.1% | -5.6% | -1.2% | exclude | — | — |
| tennis|grade:C | sport×grade | 379 | 56.7% | -14.6% | -14.6% | -14.6% | exclude | — | — |
| tennis|tier:T2 | sport×tier | 148 | 51.4% | -22.7% | -19.0% | -25.8% | exclude | — | — |
| tennis|tier:T? | sport×tier | 494 | 60.5% | -8.3% | -10.8% | -4.8% | exclude | — | — |
| volleyball | sport | 225 | 70.2% | +3.1% | +2.7% | +3.3% | allow | 0.701 | 1.45 |
| volleyball|1.0-1.4 | sport×band | 77 | 68.8% | -9.3% | -0.2% | -14.8% | exclude | — | — |
| volleyball|1.4-1.6 | sport×band | 87 | 71.3% | +3.2% | +10.5% | +0.1% | allow | 0.712 | 1.43 |
| volleyball|grade:B | sport×grade | 112 | 67.9% | -1.0% | +4.9% | -3.4% | exclude | — | — |
| volleyball|grade:C | sport×grade | 89 | 74.2% | +9.6% | +2.1% | +15.4% | allow | 0.741 | 1.37 |
| volleyball|tier:T2 | sport×tier | 121 | 71.1% | +4.4% | -3.1% | +7.2% | exclude | — | — |
| volleyball|tier:T3 | sport×tier | 104 | 69.2% | +1.6% | +7.2% | -2.4% | exclude | — | — |

## Context (not used for decisions)

Livesport-era qualified graded rows up to tuning.end (older engine, grade semantics differ):

| sport | n | hit | ROI −5% |
|---|---|---|---|
| baseball | 567 | 57.8% | +5.6% |
| basketball | 4602 | 62.1% | +0.0% |
| football | 15407 | 41.5% | -6.5% |
| handball | 1015 | 67.0% | +5.5% |
| hockey | 2222 | 61.2% | -5.2% |
| tennis | 1379 | 60.8% | -7.5% |
| volleyball | 1208 | 69.8% | -5.0% |

Supabase cross-check (settled predictions in tuning window): {'skipped': 'SUPABASE_URL / key not set'}
