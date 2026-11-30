# TOP rules – holdout report

Generated 2026-11-30T13:25:55Z. Tuning 2026-09-12..2026-11-13 (n=5923, halves split at 2026-10-28); holdout 2026-11-14..2026-11-29 (16 days). The learner never reads holdout rows. Flat 1u, draw = loss, ROI −5% = profit × 0.95; hockey/basketball/baseball 3-way quotes re-priced to the 2-way equivalent ("2-way"); "as stored" = published prices. Max DD in units at −5%. CI = bootstrap 95% (1000×) of ROI −5%.

Segment decisions: {'exclude': 78, 'inherit': 60, 'allow': 11}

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
| before | 3449 | 215.6 | 55.0% | -6.8% | -8.7% | -11.6 .. -5.9 | 307.6 |
| after (rules + floor) | 0 | 0.0 | — | — | — | — | 0.0 |
| as applied (shadow) | 2804 | 175.2 | 53.5% | -6.6% | -8.6% | -11.8 .. -5.5 | 247.22 |

| sport | before n | before hit | before ROI raw | before ROI −5% | after n | after hit | after ROI raw | after ROI −5% |
|---|---|---|---|---|---|---|---|---|
| baseball | 4 | 25.0% | -60.7% | -61.5% | 0 | — | — | — |
| basketball | 587 | 59.6% | -7.8% | -9.5% | 0 | — | — | — |
| football | 1842 | 51.3% | -5.5% | -7.7% | 0 | — | — | — |
| handball | 126 | 50.8% | -14.3% | -16.0% | 0 | — | — | — |
| hockey | 501 | 57.9% | -10.4% | -12.0% | 0 | — | — | — |
| rugby | 12 | 66.7% | -2.0% | -3.6% | 0 | — | — | — |
| tennis | 156 | 62.8% | -2.4% | -4.2% | 0 | — | — | — |
| volleyball | 221 | 63.3% | -4.2% | -5.8% | 0 | — | — | — |

### as stored

| set | n | picks/day | hit | ROI raw | ROI −5% | CI ROI −5% | max DD |
|---|---|---|---|---|---|---|---|
| before | 3449 | 215.6 | 55.0% | -3.3% | -5.4% | — | 197.16 |
| after (rules + floor) | 0 | 0.0 | — | — | — | — | 0.0 |

| sport | before n | before hit | before ROI raw | before ROI −5% | after n | after hit | after ROI raw | after ROI −5% |
|---|---|---|---|---|---|---|---|---|
| baseball | 4 | 25.0% | -60.7% | -61.5% | 0 | — | — | — |
| basketball | 587 | 59.6% | -7.8% | -9.5% | 0 | — | — | — |
| football | 1842 | 51.3% | -5.5% | -7.7% | 0 | — | — | — |
| handball | 126 | 50.8% | -14.3% | -16.0% | 0 | — | — | — |
| hockey | 501 | 57.9% | +13.4% | +10.7% | 0 | — | — | — |
| rugby | 12 | 66.7% | -2.0% | -3.6% | 0 | — | — | — |
| tennis | 156 | 62.8% | -2.4% | -4.2% | 0 | — | — | — |
| volleyball | 221 | 63.3% | -4.2% | -5.8% | 0 | — | — | — |

## TOP replay (current evaluate())

### 2-way prices

| set | n | picks/day | hit | ROI raw | ROI −5% | CI ROI −5% | max DD |
|---|---|---|---|---|---|---|---|
| before | 408 | 25.5 | 61.8% | -2.1% | -3.9% | -11.8 .. +3.7 | 26.16 |
| after (rules + floor) | 0 | 0.0 | — | — | — | — | 0.0 |
| as applied (shadow) | 241 | 15.1 | 56.8% | -6.0% | -7.9% | -18.2 .. +2.5 | 27.12 |

| sport | before n | before hit | before ROI raw | before ROI −5% | after n | after hit | after ROI raw | after ROI −5% |
|---|---|---|---|---|---|---|---|---|
| baseball | 1 | 0.0% | -100.0% | -100.0% | 0 | — | — | — |
| basketball | 127 | 65.4% | -1.5% | -3.1% | 0 | — | — | — |
| football | 74 | 35.1% | -26.2% | -28.1% | 0 | — | — | — |
| handball | 18 | 44.4% | -27.9% | -29.3% | 0 | — | — | — |
| hockey | 92 | 69.6% | +7.0% | +5.2% | 0 | — | — | — |
| rugby | 2 | 100.0% | +57.5% | +54.6% | 0 | — | — | — |
| tennis | 58 | 74.1% | +17.2% | +15.0% | 0 | — | — | — |
| volleyball | 36 | 72.2% | +2.8% | +1.3% | 0 | — | — | — |

### as stored

| set | n | picks/day | hit | ROI raw | ROI −5% | CI ROI −5% | max DD |
|---|---|---|---|---|---|---|---|
| before | 408 | 25.5 | 61.8% | +4.3% | +2.2% | — | 13.97 |
| after (rules + floor) | 0 | 0.0 | — | — | — | — | 0.0 |

| sport | before n | before hit | before ROI raw | before ROI −5% | after n | after hit | after ROI raw | after ROI −5% |
|---|---|---|---|---|---|---|---|---|
| baseball | 1 | 0.0% | -100.0% | -100.0% | 0 | — | — | — |
| basketball | 127 | 65.4% | -1.5% | -3.1% | 0 | — | — | — |
| football | 74 | 35.1% | -26.2% | -28.1% | 0 | — | — | — |
| handball | 18 | 44.4% | -27.9% | -29.3% | 0 | — | — | — |
| hockey | 92 | 69.6% | +35.6% | +32.3% | 0 | — | — | — |
| rugby | 2 | 100.0% | +57.5% | +54.6% | 0 | — | — | — |
| tennis | 58 | 74.1% | +17.2% | +15.0% | 0 | — | — | — |
| volleyball | 36 | 72.2% | +2.8% | +1.3% | 0 | — | — | — |

## Published TOP files in the holdout window

235 published (not withdrawn), 215 joined to settled holdout rows.

| set | n | picks/day | hit | ROI raw | ROI −5% | CI ROI −5% | max DD |
|---|---|---|---|---|---|---|---|
| as stored | 215 | 13.4 | 55.3% | +2.3% | -0.1% | — | 12.61 |
| 2-way | 215 | 13.4 | 55.3% | -9.2% | -11.0% | — | 30.15 |

## Rules (tuning window, non-inherit segments)

| segment | level | n | hit | ROI −5% | H1 | H2 | decision | pCal | floor |
|---|---|---|---|---|---|---|---|---|---|
| baseball | sport | 120 | 60.8% | -9.1% | -9.9% | -2.0% | exclude | — | — |
| baseball|1.4-1.6 | sport×band | 53 | 54.7% | -19.2% | -17.5% | -47.9% | exclude | — | — |
| baseball|grade:B | sport×grade | 56 | 58.9% | -13.0% | -10.7% | -36.9% | exclude | — | — |
| baseball|tier:T1 | sport×tier | 87 | 60.9% | -11.4% | -12.8% | +10.7% | exclude | — | — |
| basketball | sport | 956 | 64.5% | -2.1% | -2.1% | -2.2% | exclude | — | — |
| basketball|1.0-1.4 | sport×band | 175 | 73.1% | -2.8% | +1.8% | -9.1% | exclude | — | — |
| basketball|1.0-1.4|away | sport×band×side | 63 | 69.8% | -7.1% | +2.7% | -29.9% | exclude | — | — |
| basketball|1.0-1.4|home | sport×band×side | 112 | 75.0% | -0.3% | +1.1% | -1.8% | exclude | — | — |
| basketball|1.4-1.6 | sport×band | 401 | 65.1% | -5.2% | -5.9% | -4.1% | exclude | — | — |
| basketball|1.4-1.6|away | sport×band×side | 169 | 59.8% | -13.0% | -14.6% | -10.1% | exclude | — | — |
| basketball|1.4-1.6|home | sport×band×side | 232 | 69.0% | +0.5% | +1.4% | -0.7% | exclude | — | — |
| basketball|1.6-1.8 | sport×band | 254 | 63.0% | +3.2% | +2.4% | +4.0% | allow | 0.63 | 1.62 |
| basketball|1.6-1.8|away | sport×band×side | 108 | 68.5% | +12.5% | +6.7% | +18.2% | allow | 0.684 | 1.6 |
| basketball|1.6-1.8|home | sport×band×side | 146 | 58.9% | -3.8% | -0.4% | -8.0% | exclude | — | — |
| basketball|1.8-2.0 | sport×band | 126 | 54.0% | -2.1% | -3.7% | -0.4% | exclude | — | — |
| basketball|1.8-2.0|home | sport×band×side | 79 | 53.2% | -3.3% | -2.9% | -3.8% | exclude | — | — |
| basketball|grade:A | sport×grade | 77 | 62.3% | -2.9% | -0.7% | -3.8% | exclude | — | — |
| basketball|grade:B | sport×grade | 417 | 64.7% | -2.0% | +0.8% | -4.9% | exclude | — | — |
| basketball|grade:C | sport×grade | 462 | 64.7% | -2.1% | -4.3% | +2.1% | exclude | — | — |
| basketball|tier:T1 | sport×tier | 65 | 64.6% | -0.8% | -14.3% | +8.7% | exclude | — | — |
| basketball|tier:T2 | sport×tier | 753 | 62.8% | -4.7% | -4.3% | -5.3% | exclude | — | — |
| basketball|tier:T3 | sport×tier | 138 | 73.9% | +11.3% | +13.1% | +8.6% | allow | 0.738 | 1.38 |
| football | sport | 2896 | 52.8% | -3.9% | -4.8% | -3.4% | exclude | — | — |
| football|1.4-1.6 | sport×band | 383 | 65.0% | -1.7% | -0.2% | -2.7% | exclude | — | — |
| football|1.4-1.6|away | sport×band×side | 153 | 68.0% | +2.8% | +4.1% | +1.9% | allow | 0.679 | 1.5 |
| football|1.4-1.6|home | sport×band×side | 230 | 63.0% | -4.7% | -3.1% | -5.7% | exclude | — | — |
| football|1.6-1.8 | sport×band | 832 | 55.4% | -8.4% | -9.8% | -7.6% | exclude | — | — |
| football|1.6-1.8|away | sport×band×side | 306 | 59.2% | -2.3% | +1.3% | -5.1% | exclude | — | — |
| football|1.6-1.8|home | sport×band×side | 526 | 53.2% | -12.0% | -17.9% | -8.9% | exclude | — | — |
| football|1.8-2.0 | sport×band | 613 | 54.3% | -0.3% | -3.8% | +1.8% | exclude | — | — |
| football|1.8-2.0|away | sport×band×side | 275 | 56.7% | +4.2% | -4.0% | +9.1% | exclude | — | — |
| football|1.8-2.0|home | sport×band×side | 338 | 52.4% | -3.9% | -3.6% | -4.0% | exclude | — | — |
| football|2.0-2.5 | sport×band | 1009 | 46.2% | -2.8% | -3.5% | -2.3% | exclude | — | — |
| football|2.0-2.5|away | sport×band×side | 508 | 45.5% | -4.1% | -6.9% | -2.4% | exclude | — | — |
| football|2.0-2.5|home | sport×band×side | 501 | 46.9% | -1.4% | +0.4% | -2.3% | exclude | — | — |
| football|2.5+ | sport×band | 59 | 35.6% | -12.2% | +5.5% | -22.0% | exclude | — | — |
| football|grade:A | sport×grade | 89 | 53.9% | -4.1% | -6.1% | -3.4% | exclude | — | — |
| football|grade:B | sport×grade | 910 | 56.2% | +0.8% | +0.9% | +0.8% | allow | 0.561 | 1.83 |
| football|grade:C | sport×grade | 1897 | 51.2% | -6.2% | -7.1% | -5.6% | exclude | — | — |
| football|tier:T1 | sport×tier | 369 | 48.0% | -13.2% | -18.0% | -10.6% | exclude | — | — |
| football|tier:T2 | sport×tier | 1923 | 54.0% | -2.0% | -3.6% | -1.0% | exclude | — | — |
| football|tier:T3 | sport×tier | 604 | 52.2% | -4.5% | -0.8% | -6.3% | exclude | — | — |
| handball | sport | 187 | 59.4% | -2.9% | -0.3% | -7.7% | exclude | — | — |
| handball|1.4-1.6 | sport×band | 50 | 62.0% | -6.8% | -1.6% | -23.2% | exclude | — | — |
| handball|1.6-1.8 | sport×band | 86 | 62.8% | +2.1% | +9.3% | -9.0% | exclude | — | — |
| handball|1.6-1.8|home | sport×band×side | 56 | 62.5% | +2.1% | +12.4% | -11.6% | exclude | — | — |
| handball|grade:B | sport×grade | 79 | 67.1% | +9.2% | +18.2% | -2.6% | exclude | — | — |
| handball|grade:C | sport×grade | 93 | 53.8% | -11.4% | -9.1% | -18.1% | exclude | — | — |
| handball|tier:T2 | sport×tier | 125 | 64.0% | +4.7% | +4.3% | +6.1% | allow | 0.639 | 1.6 |
| handball|tier:T3 | sport×tier | 62 | 50.0% | -18.1% | -17.9% | -18.2% | exclude | — | — |
| hockey | sport | 983 | 62.3% | -7.6% | -6.8% | -9.4% | exclude | — | — |
| hockey|1.0-1.4 | sport×band | 282 | 69.5% | -10.2% | -7.9% | -22.7% | exclude | — | — |
| hockey|1.0-1.4|away | sport×band×side | 111 | 63.1% | -18.4% | -16.1% | -34.5% | exclude | — | — |
| hockey|1.0-1.4|home | sport×band×side | 171 | 73.7% | -4.9% | -2.2% | -17.2% | exclude | — | — |
| hockey|1.4-1.6 | sport×band | 331 | 63.4% | -6.6% | -7.5% | -4.8% | exclude | — | — |
| hockey|1.4-1.6|away | sport×band×side | 130 | 56.9% | -15.8% | -13.8% | -19.2% | exclude | — | — |
| hockey|1.4-1.6|home | sport×band×side | 201 | 67.7% | -0.7% | -3.8% | +6.0% | exclude | — | — |
| hockey|1.6-1.8 | sport×band | 313 | 57.2% | -4.9% | -1.5% | -10.0% | exclude | — | — |
| hockey|1.6-1.8|away | sport×band×side | 144 | 56.9% | -5.4% | +3.0% | -16.3% | exclude | — | — |
| hockey|1.6-1.8|home | sport×band×side | 169 | 57.4% | -4.6% | -4.9% | -3.9% | exclude | — | — |
| hockey|1.8-2.0 | sport×band | 57 | 47.4% | -15.1% | -24.0% | -2.8% | exclude | — | — |
| hockey|grade:A | sport×grade | 107 | 67.3% | +1.3% | -7.6% | +9.5% | exclude | — | — |
| hockey|grade:B | sport×grade | 422 | 62.8% | -7.0% | -6.1% | -8.4% | exclude | — | — |
| hockey|grade:C | sport×grade | 454 | 60.6% | -10.3% | -7.2% | -23.1% | exclude | — | — |
| hockey|tier:T1 | sport×tier | 88 | 65.9% | +2.7% | +1.6% | +6.2% | allow | 0.658 | 1.55 |
| hockey|tier:T2 | sport×tier | 842 | 62.8% | -7.1% | -6.3% | -8.7% | exclude | — | — |
| hockey|tier:T3 | sport×tier | 53 | 47.2% | -32.6% | -28.3% | -43.5% | exclude | — | — |
| rugby | sport | 34 | 64.7% | -9.0% | -10.4% | -6.5% | exclude | — | — |
| tennis | sport | 594 | 57.7% | -12.8% | -12.7% | -12.9% | exclude | — | — |
| tennis|1.0-1.4 | sport×band | 73 | 65.8% | -11.6% | -14.5% | -7.3% | exclude | — | — |
| tennis|1.4-1.6 | sport×band | 292 | 61.0% | -11.3% | -7.4% | -15.8% | exclude | — | — |
| tennis|1.4-1.6|away | sport×band×side | 122 | 59.8% | -13.0% | -12.7% | -13.3% | exclude | — | — |
| tennis|1.4-1.6|home | sport×band×side | 170 | 61.8% | -10.1% | -3.9% | -17.7% | exclude | — | — |
| tennis|1.6-1.8 | sport×band | 178 | 53.9% | -11.9% | -14.6% | -7.9% | exclude | — | — |
| tennis|1.6-1.8|away | sport×band×side | 66 | 57.6% | -6.0% | -16.9% | +11.8% | exclude | — | — |
| tennis|1.6-1.8|home | sport×band×side | 112 | 51.8% | -15.3% | -13.2% | -18.1% | exclude | — | — |
| tennis|1.8-2.0 | sport×band | 51 | 41.2% | -26.6% | -29.7% | -20.9% | exclude | — | — |
| tennis|grade:A | sport×grade | 72 | 56.9% | -12.1% | -14.1% | -11.1% | exclude | — | — |
| tennis|grade:B | sport×grade | 175 | 61.7% | -7.0% | -8.0% | -6.1% | exclude | — | — |
| tennis|grade:C | sport×grade | 347 | 55.9% | -15.9% | -14.3% | -19.1% | exclude | — | — |
| tennis|tier:T2 | sport×tier | 135 | 50.4% | -24.3% | -21.5% | -26.2% | exclude | — | — |
| tennis|tier:T? | sport×tier | 432 | 59.5% | -10.2% | -11.5% | -8.0% | exclude | — | — |
| volleyball | sport | 153 | 73.9% | +7.8% | +4.7% | +10.7% | allow | 0.736 | 1.38 |
| volleyball|1.0-1.4 | sport×band | 53 | 75.5% | -0.8% | -1.2% | -0.4% | exclude | — | — |
| volleyball|1.4-1.6 | sport×band | 56 | 76.8% | +10.2% | +9.4% | +10.9% | allow | 0.767 | 1.4 |
| volleyball|grade:B | sport×grade | 76 | 71.1% | +3.8% | +6.5% | +2.2% | allow | 0.711 | 1.43 |
| volleyball|grade:C | sport×grade | 64 | 78.1% | +14.4% | +2.1% | +33.4% | allow | 0.78 | 1.3 |
| volleyball|tier:T2 | sport×tier | 76 | 75.0% | +9.9% | -3.1% | +20.0% | exclude | — | — |
| volleyball|tier:T3 | sport×tier | 77 | 72.7% | +5.7% | +11.2% | -0.2% | exclude | — | — |

## Context (not used for decisions)

Livesport-era qualified graded rows up to tuning.end (older engine, grade semantics differ):

| sport | n | hit | ROI −5% |
|---|---|---|---|
| baseball | 554 | 58.5% | +6.9% |
| basketball | 4237 | 62.0% | +0.1% |
| football | 15019 | 41.5% | -6.5% |
| handball | 956 | 66.7% | -2.9% |
| hockey | 2069 | 60.8% | -5.7% |
| tennis | 1315 | 60.1% | -8.5% |
| volleyball | 1097 | 69.1% | -6.3% |

Supabase cross-check (settled predictions in tuning window): {'skipped': 'SUPABASE_URL / key not set'}
