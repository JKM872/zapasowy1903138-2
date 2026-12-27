// ============================================================================
// LeagueGroup – collapsible league section with market column headers
// ============================================================================
'use client'

import { useState } from 'react'
import { ChevronDown } from 'lucide-react'
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from '@/components/ui/collapsible'
import { cn } from '@/lib/utils'
import { SportIcon } from '@/components/shared/SportIcon'
import { getCompetitionHeaderTheme } from '@/lib/constants'
import { marketLayout } from './marketGrid'

interface Props {
  league: string
  country?: string | null
  /** Sport of this league; decides two-way versus three-way market columns. */
  sport?: string | null
  matchCount: number
  hasLive?: boolean
  defaultOpen?: boolean
  children: React.ReactNode
}

export function LeagueGroup({
  league,
  country,
  sport,
  matchCount,
  hasLive = false,
  defaultOpen = true,
  children,
}: Props) {
  const [open, setOpen] = useState(defaultOpen)
  const { gridClass, columns } = marketLayout(sport)
  const theme = getCompetitionHeaderTheme(sport, country, league)

  return (
    <div className="mb-3 overflow-hidden rounded-lg border border-border bg-card">
      <Collapsible open={open} onOpenChange={setOpen}>
        <CollapsibleTrigger asChild>
          <button
            className={cn(
              'w-full items-center border-b border-border/60 text-left transition-colors',
              // Same template as the rows, so the 1-X-2 labels sit exactly above
              // their odds buttons.
              gridClass,
              theme.headerBg,
              theme.text,
            )}
          >
            {/* Sport accent bar + glyph in the time column */}
            <span className="flex items-center justify-center gap-1.5 py-2">
              <span className={cn('h-4 w-1 shrink-0 rounded-full', theme.accentBar)} aria-hidden="true" />
              <SportIcon sport={sport} className="h-4 w-4 shrink-0 opacity-95" />
            </span>

            {/* League name */}
            <span className="flex min-w-0 items-center gap-1.5 px-2 py-2">
              {hasLive && (
                <span className="relative flex h-2 w-2 shrink-0">
                  <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-red-400 opacity-85" />
                  <span className="relative inline-flex h-2 w-2 rounded-full bg-live-solid ring-1 ring-white/70" />
                </span>
              )}
              {country && (
                <>
                  <span className={cn('shrink-0 text-[10px] font-semibold uppercase tracking-wide', theme.subText)}>
                    {country}
                  </span>
                  <span className={cn('opacity-50', theme.subText)}>·</span>
                </>
              )}
              <span className="font-display truncate text-xs font-bold tracking-tight sm:text-[13px]">
                {league}
              </span>
              <span className={cn('shrink-0 rounded px-1.5 py-0 font-mono text-[10px] font-semibold tabular-nums', theme.badgeBg)}>
                {matchCount}
              </span>
              <ChevronDown
                className={cn(
                  'ml-auto h-3.5 w-3.5 shrink-0 opacity-75 transition-transform duration-200',
                  open && 'rotate-180',
                )}
              />
            </span>

            {/* Market column headers */}
            {columns.map(outcome => (
              <span
                key={outcome}
                className={cn('hidden items-center justify-center py-2 font-mono text-[10px] font-bold lg:flex', theme.subText)}
              >
                {outcome}
              </span>
            ))}

            {/* Confidence / probability column */}
            <span className={cn('hidden items-center justify-end pr-2 font-mono text-[10px] font-bold lg:flex', theme.subText)}>
              Prob
            </span>
          </button>
        </CollapsibleTrigger>

        <CollapsibleContent>
          <div className="bg-card">{children}</div>
        </CollapsibleContent>
      </Collapsible>
    </div>
  )
}
