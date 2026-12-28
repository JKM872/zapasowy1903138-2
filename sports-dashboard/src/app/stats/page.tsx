// ============================================================================
// Stats Page - strictly separated Match Winner (Core Model) vs Over/Under & BTTS
// ============================================================================
'use client'

import { useState } from 'react'
import Link from 'next/link'
import { ArrowRight, Crown, Layers, Loader2, ShieldCheck, Trophy } from 'lucide-react'
import { StatsOverview } from '@/components/stats/StatsOverview'
import { AccuracyChart } from '@/components/stats/AccuracyChart'
import { SportBreakdown } from '@/components/stats/SportBreakdown'
import { MonthlyPerformanceTable } from '@/components/top/MonthlyPerformanceTable'
import { SeoMethodologySection } from '@/components/shared/SeoMethodologySection'
import { useStats } from '@/hooks/useMatches'
import { cn } from '@/lib/utils'
import type { MarketRecordSummary } from '@/lib/types'

function fmtSignedPct(v: number | null | undefined) {
  if (v === null || v === undefined) return '-'
  return `${v > 0 ? '+' : ''}${v.toFixed(1)}%`
}

function fmtUnits(v: number | null | undefined) {
  if (v === null || v === undefined) return '-'
  return `${v > 0 ? '+' : ''}${v.toFixed(2)}u`
}

function SecondaryMarketCard({
  title,
  badge,
  badgeTone = 'neutral',
  record,
  note,
}: {
  title: string
  badge: string
  badgeTone?: 'emerald' | 'amber' | 'neutral'
  record?: MarketRecordSummary | null
  note: string
}) {
  const roi = record?.roiPct ?? null
  const badgeCls =
    badgeTone === 'emerald'
      ? 'border-emerald-500/35 bg-emerald-500/10 text-emerald-500'
      : badgeTone === 'amber'
        ? 'border-amber-500/35 bg-amber-500/10 text-amber-400'
        : 'border-border bg-muted/40 text-muted-foreground'

  return (
    <div className="rounded-xl border border-border bg-card p-4 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-bold text-foreground">{title}</h3>
        <span className={cn('rounded-full border px-2 py-0.5 text-[10px] font-semibold', badgeCls)}>
          {badge}
        </span>
      </div>

      {record && record.n > 0 ? (
        <div className="grid grid-cols-3 gap-2 rounded-lg border border-border/70 bg-background/60 p-3 text-center tabular-nums">
          <div>
            <p className="text-[10px] uppercase tracking-wide text-muted-foreground">Hit Rate</p>
            <p className="mt-0.5 text-base font-bold text-foreground">
              {record.hitPct != null ? `${record.hitPct.toFixed(1)}%` : '-'}
            </p>
            <p className="text-[10px] text-muted-foreground">{record.won}/{record.n}</p>
          </div>
          <div>
            <p className="text-[10px] uppercase tracking-wide text-muted-foreground">Flat ROI</p>
            <p
              className={cn(
                'mt-0.5 text-base font-bold',
                roi != null && roi > 0 && 'text-emerald-500',
                roi != null && roi < 0 && 'text-rose-500',
              )}
            >
              {fmtSignedPct(roi)}
            </p>
            <p className="text-[10px] text-muted-foreground">
              {record.avgOdds != null ? `avg ${record.avgOdds.toFixed(2)}` : '1u flat'}
            </p>
          </div>
          <div>
            <p className="text-[10px] uppercase tracking-wide text-muted-foreground">Profit</p>
            <p
              className={cn(
                'mt-0.5 text-base font-bold font-mono',
                (record.profitUnits ?? 0) > 0 && 'text-emerald-500',
                (record.profitUnits ?? 0) < 0 && 'text-rose-500',
              )}
            >
              {fmtUnits(record.profitUnits)}
            </p>
            <p className="text-[10px] text-muted-foreground">{record.n} settled</p>
          </div>
        </div>
      ) : (
        <p className="text-xs text-muted-foreground">Settled sample building up.</p>
      )}

      <p className="text-[11px] leading-relaxed text-muted-foreground">{note}</p>
    </div>
  )
}

export default function StatsPage() {
  const { data, isLoading, isError, error } = useStats()
  const [monthlyScope, setMonthlyScope] = useState<'grade_a' | 'all_top'>('grade_a')
  const mwA = data?.match_winner?.grade_a
  const monthlyA = data?.match_winner?.monthly_grade_a ?? []
  const monthlyAll = data?.match_winner?.monthly_all ?? []
  const effectiveScope = monthlyScope === 'grade_a' && monthlyA.length > 0
    ? 'grade_a'
    : (monthlyAll.length > 0 ? 'all_top' : 'grade_a')
  const activeMonths = effectiveScope === 'grade_a' ? monthlyA : monthlyAll
  const activeMonthlyTotal = effectiveScope === 'grade_a'
    ? data?.match_winner?.grade_a
    : data?.match_winner?.all_top
  const tb = data?.totals_and_btts

  return (
    <div className="mx-auto max-w-6xl space-y-6 px-3 py-6 sm:px-4">
      <div>
        <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">Stats</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Match Winner core model statistics tracked strictly separately from Over/Under and BTTS markets.
        </p>
      </div>

      {isLoading && (
        <div className="flex items-center justify-center py-20">
          <Loader2 className="h-8 w-8 animate-spin text-muted-foreground" />
        </div>
      )}

      {isError && (
        <div className="rounded-md border border-destructive/50 bg-destructive/10 p-4 text-sm text-destructive">
          Couldn&apos;t load stats: {(error as Error)?.message ?? 'unknown error'}
        </div>
      )}

      {data && (
        <>
          {/* Section 1: Core Match Winner Statistics (1X2 & 2-Way only) */}
          <section aria-label="Match Winner Statistics" className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <Trophy className="h-5 w-5 text-emerald-500" />
                <h2 className="text-lg font-bold tracking-tight text-foreground">
                  Match Winner Statistics (Core Model)
                </h2>
                <span className="inline-flex items-center gap-1 rounded-full border border-emerald-500/35 bg-emerald-500/10 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-500">
                  <ShieldCheck className="h-3 w-3" /> 1X2 &amp; 2-Way Only (Excludes O/U &amp; BTTS)
                </span>
              </div>
              <Link
                href="/top"
                className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-500 hover:underline"
              >
                Inspect Top Picks Archive <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </div>

            {mwA && mwA.settled > 0 && (
              <div className="rounded-xl border border-emerald-500/35 bg-emerald-500/[0.05] p-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <div className="space-y-1">
                  <p className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-emerald-500">
                    <Crown className="h-3.5 w-3.5 text-amber-400" />
                    Core Match Winner Flagship (Grade A)
                  </p>
                  <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1 tabular-nums">
                    <span className="text-2xl font-extrabold text-emerald-500">
                      {fmtSignedPct(mwA.roi)} ROI
                    </span>
                    <span className="text-sm font-mono font-bold text-foreground">
                      {fmtUnits(mwA.profitUnits)}
                    </span>
                    <span className="text-xs text-muted-foreground">
                      Hit rate <strong className="text-foreground">{mwA.hitRate != null ? `${mwA.hitRate.toFixed(1)}%` : '-'}</strong> ({mwA.won}/{mwA.settled} settled)
                    </span>
                  </div>
                </div>
                <Link
                  href="/top"
                  className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-emerald-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-emerald-500 transition-colors shrink-0"
                >
                  View Match Winner Ledger <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </div>
            )}

            <StatsOverview data={data} />

            {activeMonths.length > 0 && (
              <MonthlyPerformanceTable
                months={activeMonths}
                total={activeMonthlyTotal}
                title={effectiveScope === 'grade_a'
                  ? 'Monthly Performance (Grade A)'
                  : 'Monthly Performance (All TOP)'}
                subtitle="Settled Match Winner 1-unit flat record month by month, with the cumulative All-Time total at the bottom."
                headerRight={monthlyA.length > 0 && monthlyAll.length > 0 ? (
                  <div className="inline-flex rounded-lg border border-border bg-muted/40 p-0.5 text-xs">
                    <button
                      type="button"
                      onClick={() => setMonthlyScope('grade_a')}
                      className={cn(
                        'rounded-md px-2.5 py-1 font-medium transition-colors',
                        effectiveScope === 'grade_a'
                          ? 'bg-background text-foreground shadow-xs'
                          : 'text-muted-foreground hover:text-foreground',
                      )}
                    >
                      Grade A
                    </button>
                    <button
                      type="button"
                      onClick={() => setMonthlyScope('all_top')}
                      className={cn(
                        'rounded-md px-2.5 py-1 font-medium transition-colors',
                        effectiveScope === 'all_top'
                          ? 'bg-background text-foreground shadow-xs'
                          : 'text-muted-foreground hover:text-foreground',
                      )}
                    >
                      All TOP
                    </button>
                  </div>
                ) : undefined}
              />
            )}

            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              <AccuracyChart sportStats={data.sport_breakdown ?? []} />
              <SportBreakdown sportStats={data.sport_breakdown ?? []} />
            </div>
          </section>

          {/* Section 2: Separate Over/Under & BTTS Statistics */}
          {tb && (
            <section
              aria-label="Over/Under and BTTS Separate Statistics"
              className="space-y-4 border-t border-border/70 pt-6"
            >
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <Layers className="h-5 w-5 text-sky-400" />
                    <h2 className="text-lg font-bold tracking-tight text-foreground">
                      Over/Under &amp; BTTS Statistics (Separate Ledger)
                    </h2>
                    <span className="rounded-full border border-border bg-muted/50 px-2.5 py-0.5 text-[11px] font-medium text-muted-foreground">
                      Tracked Separately from Match Winner
                    </span>
                  </div>
                  <p className="max-w-3xl text-xs leading-relaxed text-muted-foreground">
                    PicklyPro&apos;s primary software model was engineered for Match Winner (1X2 and 2-Way) forecasting. Over/Under totals, Both Teams to Score (BTTS), and Sets O/U are audited independently below so each secondary market is judged on its own results without distorting Match Winner accuracy.
                  </p>
                </div>
                <Link
                  href="/totals"
                  className="inline-flex items-center gap-1 rounded-lg border border-border bg-card px-3 py-1.5 text-xs font-medium text-foreground hover:bg-accent transition-colors shrink-0"
                >
                  Open Lines &amp; Totals <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </div>

              <div className="grid gap-4 md:grid-cols-3">
                <SecondaryMarketCard
                  title="Over / Under (Totals)"
                  badge="Pinnacle Anchored"
                  badgeTone={(tb.over_under?.roiPct ?? 0) > 0 ? 'emerald' : 'neutral'}
                  record={tb.over_under}
                  note="Goals and points Over/Under markets anchored to main balanced Pinnacle lines."
                />
                <SecondaryMarketCard
                  title="BTTS (Both Teams to Score)"
                  badge="Separate Experimental Market"
                  badgeTone="amber"
                  record={tb.btts}
                  note="Tracked strictly outside Match Winner and Over/Under headlines while BTTS filters are recalibrated."
                />
                <SecondaryMarketCard
                  title="Sets O/U (Tennis & Volleyball)"
                  badge="Separate Secondary Market"
                  badgeTone="neutral"
                  record={tb.sets_ou}
                  note="Small-sample set total markets audited independently from core match winner records."
                />
              </div>
            </section>
          )}
        </>
      )}

      <SeoMethodologySection
        title="How PicklyPro Public Stats & ROI Are Audited"
        intro="Every tracked fixture on PicklyPro is logged automatically prior to kick-off and evaluated against official full-time results. Match Winner (1X2 and 2-Way) statistics are kept strictly separate from Over/Under and BTTS secondary ledgers so every market is audited transparently."
        highlights={[
          {
            heading: 'Match Winner Core vs Secondary Totals/BTTS Ledgers',
            body: 'Our primary quantitative model targets Match Winner outcomes (1X2 and 2-Way). Secondary goal, point, and BTTS markets are logged in their own separate statistics so each market can be evaluated independently.',
          },
          {
            heading: 'Flat-Stake 1-Unit Accounting & CLV',
            body: 'All headline ROI figures use a consistent 1-unit flat stake at benchmark entry odds recorded before kick-off, compared against sharp closing prices such as Pinnacle across 9 sports.',
          },
        ]}
        faqs={[
          {
            question: 'Why are Over/Under and BTTS separated from Match Winner stats?',
            answer: 'Match Winner models and goal/BTTS models behave differently. Separating them ensures you can audit core Match Winner accuracy and ROI cleanly while also inspecting Over/Under and BTTS performance individually.',
          },
          {
            question: 'Are losing picks ever deleted from PicklyPro stats?',
            answer: 'No. Every published selection stays permanently in the public settled ledger, including losses, draws, and pre-match withdrawals.',
          },
          {
            question: 'Where can I inspect individual settled picks?',
            answer: 'Visit Top Picks for Match Winner archives, or Lines & Totals for individual Over/Under and BTTS line-coverage results.',
          },
        ]}
      />
    </div>
  )
}
