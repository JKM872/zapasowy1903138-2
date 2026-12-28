'use client'

import type { ReactNode } from 'react'
import { CalendarRange } from 'lucide-react'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { cn } from '@/lib/utils'

export interface MonthlyTableRow {
  month: string
  picks?: number
  settled: number
  won: number
  lost?: number
  pending?: number
  hitRate: number | null
  roi: number | null
  profitUnits: number | null
}

export interface MonthlyTableTotal {
  picks?: number
  settled: number
  won: number
  pending?: number
  hitRate: number | null
  roi: number | null
  profitUnits: number | null
}

function formatMonthLabel(ym: string): string {
  const parts = String(ym || '').split('-')
  if (parts.length !== 2) return ym
  const year = Number(parts[0])
  const month = Number(parts[1])
  if (!Number.isFinite(year) || !Number.isFinite(month) || month < 1 || month > 12) return ym
  return new Date(Date.UTC(year, month - 1, 1)).toLocaleDateString('en-US', {
    month: 'short',
    year: 'numeric',
    timeZone: 'UTC',
  })
}

function fmtSignedPct(v: number | null | undefined): string {
  if (v === null || v === undefined || Number.isNaN(v)) return '-'
  return `${v > 0 ? '+' : ''}${v.toFixed(1)}%`
}

function fmtPct(v: number | null | undefined): string {
  if (v === null || v === undefined || Number.isNaN(v)) return '-'
  return `${v.toFixed(1)}%`
}

function fmtUnits(v: number | null | undefined): string {
  if (v === null || v === undefined || Number.isNaN(v)) return '-'
  return `${v > 0 ? '+' : ''}${v.toFixed(2)}u`
}

function deriveTotal(months: MonthlyTableRow[]): MonthlyTableTotal {
  const settled = months.reduce((acc, r) => acc + (r.settled || 0), 0)
  const won = months.reduce((acc, r) => acc + (r.won || 0), 0)
  const pending = months.reduce((acc, r) => acc + (r.pending || 0), 0)
  const hasProfit = months.some((r) => typeof r.profitUnits === 'number')
  const profitUnits = hasProfit
    ? months.reduce((acc, r) => acc + (r.profitUnits ?? 0), 0)
    : null
  const hitRate = settled > 0 ? (won / settled) * 100 : null
  const roi = settled > 0 && profitUnits !== null ? (profitUnits / settled) * 100 : null
  return { settled, won, pending, hitRate, roi, profitUnits }
}

export function MonthlyPerformanceTable({
  months,
  total,
  title = 'Monthly Performance',
  subtitle = 'Month-by-month 1-unit flat record with the cumulative All-Time total at the bottom.',
  headerRight,
}: {
  months: MonthlyTableRow[]
  total?: MonthlyTableTotal | null
  title?: string
  subtitle?: string
  headerRight?: ReactNode
}) {
  if (!months || months.length === 0) return null

  const footer = total && (total.settled > 0 || (total.pending ?? 0) > 0)
    ? total
    : deriveTotal(months)
  const totalLost = Math.max(0, (footer.settled || 0) - (footer.won || 0))
  const totalPending = footer.pending ?? months.reduce((acc, r) => acc + (r.pending || 0), 0)

  return (
    <Card>
      <CardHeader className="pb-3">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="space-y-1">
            <CardTitle className="flex items-center gap-2 text-base">
              <CalendarRange className="h-4 w-4 text-primary" />
              {title}
            </CardTitle>
            <CardDescription>{subtitle}</CardDescription>
          </div>
          {headerRight}
        </div>
      </CardHeader>
      <CardContent className="pt-0">
        <div className="overflow-x-auto rounded-lg border border-border/80">
          <table className="w-full min-w-[560px] border-collapse text-sm">
            <thead>
              <tr className="border-b border-border bg-muted/40 text-left text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
                <th className="px-3 py-2.5 sm:px-4">Month</th>
                <th className="px-3 py-2.5 text-right sm:px-4">Record (W–L)</th>
                <th className="px-3 py-2.5 text-right sm:px-4">Settled</th>
                <th className="px-3 py-2.5 text-right sm:px-4">Hit Rate</th>
                <th className="px-3 py-2.5 text-right sm:px-4">Flat Profit (1u)</th>
                <th className="px-3 py-2.5 text-right sm:px-4">Flat ROI</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border/70">
              {months.map((row) => {
                const lost = row.lost ?? Math.max(0, (row.settled || 0) - (row.won || 0))
                const pending = row.pending ?? 0
                const roi = row.roi
                const profit = row.profitUnits
                return (
                  <tr
                    key={row.month}
                    className="transition-colors hover:bg-muted/30"
                  >
                    <td className="px-3 py-2.5 font-medium text-foreground sm:px-4">
                      <div className="flex flex-wrap items-center gap-2">
                        <span>{formatMonthLabel(row.month)}</span>
                        {pending > 0 && (
                          <span className="rounded-full border border-border bg-muted/50 px-1.5 py-0.5 text-[10px] font-normal text-muted-foreground tabular-nums">
                            +{pending} pending
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="px-3 py-2.5 text-right font-mono text-xs tabular-nums text-foreground sm:px-4 sm:text-sm">
                      {row.settled > 0 ? `${row.won}–${lost}` : '-'}
                    </td>
                    <td className="px-3 py-2.5 text-right tabular-nums text-muted-foreground sm:px-4">
                      {row.settled}
                    </td>
                    <td className="px-3 py-2.5 text-right tabular-nums text-foreground sm:px-4">
                      {fmtPct(row.hitRate)}
                    </td>
                    <td
                      className={cn(
                        'px-3 py-2.5 text-right font-mono font-medium tabular-nums sm:px-4',
                        profit != null && profit > 0 && 'text-emerald-600 dark:text-emerald-400',
                        profit != null && profit < 0 && 'text-red-600 dark:text-red-400',
                        (profit == null || profit === 0) && 'text-muted-foreground',
                      )}
                    >
                      {fmtUnits(profit)}
                    </td>
                    <td className="px-3 py-2.5 text-right tabular-nums sm:px-4">
                      {roi != null ? (
                        <span
                          className={cn(
                            'inline-flex min-w-[64px] items-center justify-center rounded-full border px-2 py-0.5 text-xs font-semibold',
                            roi > 0 && 'border-emerald-500/30 bg-emerald-500/10 text-emerald-600 dark:text-emerald-400',
                            roi < 0 && 'border-red-500/30 bg-red-500/10 text-red-600 dark:text-red-400',
                            roi === 0 && 'border-border bg-muted/50 text-muted-foreground',
                          )}
                        >
                          {fmtSignedPct(roi)}
                        </span>
                      ) : (
                        <span className="text-muted-foreground">-</span>
                      )}
                    </td>
                  </tr>
                )
              })}
            </tbody>
            <tfoot>
              <tr className="border-t-2 border-border bg-muted/50 font-semibold">
                <td className="px-3 py-3 text-foreground sm:px-4">
                  <div className="flex flex-wrap items-center gap-2">
                    <span>All-Time Total</span>
                    <span className="text-[11px] font-normal text-muted-foreground">
                      {months.length} {months.length === 1 ? 'month' : 'months'}
                      {totalPending > 0 ? ` · ${totalPending} pending` : ''}
                    </span>
                  </div>
                </td>
                <td className="px-3 py-3 text-right font-mono text-xs tabular-nums text-foreground sm:px-4 sm:text-sm">
                  {footer.settled > 0 ? `${footer.won}–${totalLost}` : '-'}
                </td>
                <td className="px-3 py-3 text-right tabular-nums text-foreground sm:px-4">
                  {footer.settled}
                </td>
                <td className="px-3 py-3 text-right tabular-nums text-foreground sm:px-4">
                  {fmtPct(footer.hitRate)}
                </td>
                <td
                  className={cn(
                    'px-3 py-3 text-right font-mono tabular-nums sm:px-4',
                    footer.profitUnits != null && footer.profitUnits > 0 && 'text-emerald-600 dark:text-emerald-400',
                    footer.profitUnits != null && footer.profitUnits < 0 && 'text-red-600 dark:text-red-400',
                    (footer.profitUnits == null || footer.profitUnits === 0) && 'text-muted-foreground',
                  )}
                >
                  {fmtUnits(footer.profitUnits)}
                </td>
                <td className="px-3 py-3 text-right tabular-nums sm:px-4">
                  {footer.roi != null ? (
                    <span
                      className={cn(
                        'inline-flex min-w-[64px] items-center justify-center rounded-full border px-2 py-0.5 text-xs font-bold',
                        footer.roi > 0 && 'border-emerald-500/40 bg-emerald-500/15 text-emerald-600 dark:text-emerald-400',
                        footer.roi < 0 && 'border-red-500/40 bg-red-500/15 text-red-600 dark:text-red-400',
                        footer.roi === 0 && 'border-border bg-muted text-muted-foreground',
                      )}
                    >
                      {fmtSignedPct(footer.roi)}
                    </span>
                  ) : (
                    <span className="text-muted-foreground">-</span>
                  )}
                </td>
              </tr>
            </tfoot>
          </table>
        </div>
      </CardContent>
    </Card>
  )
}
