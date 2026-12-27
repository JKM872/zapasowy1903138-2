// ============================================================================
// SportSidebar – bookmaker-style sport tree with nested leagues
// ============================================================================
'use client'

import { useMemo } from 'react'
import { ChevronDown, X } from 'lucide-react'
import { cn } from '@/lib/utils'
import { sportsFromCounts } from '@/lib/constants'
import { SportIcon } from '@/components/shared/SportIcon'
import { useFilterStore } from '@/store/filterStore'
import type { Match, Sport } from '@/lib/types'

interface Props {
  /** Per-sport totals from the API. Drives the list, so counts always tally. */
  sportCounts?: Record<string, number>
  /** Current page of matches, used to list leagues under the selected sport. */
  matches?: Match[]
  /** Called after a selection, so the mobile sheet can close itself. */
  onNavigate?: () => void
  className?: string
}

export function SportSidebar({
  sportCounts = {},
  matches = [],
  onNavigate,
  className,
}: Props) {
  const { sport: activeSport, league: activeLeague, setSport, setLeague } = useFilterStore()

  const sports = sportsFromCounts(sportCounts)
  const total = Object.values(sportCounts).reduce((a, b) => a + b, 0)

  /**
   * Leagues of the selected sport, most events first. Derived from the loaded
   * page rather than a separate endpoint, so it mirrors exactly what the list
   * below can show.
   */
  const leagues = useMemo(() => {
    if (activeSport === 'all') return []
    const counts = new Map<string, number>()
    for (const m of matches) {
      if (m.sport !== activeSport || !m.league) continue
      counts.set(m.league, (counts.get(m.league) ?? 0) + 1)
    }
    return [...counts.entries()]
      .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0], 'en'))
  }, [matches, activeSport])

  function selectSport(id: Sport | 'all') {
    setSport(id)
    if (id === 'all') onNavigate?.()
  }

  return (
    <nav className={cn('flex flex-col gap-1 text-sm', className)} aria-label="Sports">
      <p className="px-2 pb-1 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
        Sports
      </p>

      <button
        type="button"
        onClick={() => selectSport('all')}
        className={cn(
          'flex w-full items-center gap-2 whitespace-nowrap rounded-md border px-2 py-1.5 text-left transition-colors',
          activeSport === 'all'
            ? 'border-ev-solid bg-ev-tint font-bold text-on-ev-tint'
            : 'border-transparent text-foreground/85 hover:bg-panel-hover',
        )}
      >
        <span className={cn('h-2 w-2 shrink-0 rounded-full', activeSport === 'all' ? 'bg-ev-solid' : 'bg-cobalt-solid')} />
        <span className="min-w-0 flex-1 whitespace-nowrap">All Sports</span>
        <span className="shrink-0 font-mono text-xs tabular-nums opacity-80">{total}</span>
      </button>

      {sports.map(({ config, count }) => {
        const isActive = activeSport === config.id
        return (
          <div key={config.id}>
            <button
              type="button"
              onClick={() => selectSport(config.id as Sport)}
              aria-expanded={isActive}
              className={cn(
                'flex w-full items-center gap-2 whitespace-nowrap rounded-md border px-2 py-1.5 text-left transition-colors',
                isActive
                  ? 'border-primary bg-primary font-bold text-primary-foreground'
                  : 'border-transparent text-foreground/85 hover:bg-panel-hover',
              )}
            >
              <span className={cn('h-2 w-2 shrink-0 rounded-full', isActive ? 'bg-white' : config.dotBg)} />
              <SportIcon
                sport={config.id}
                className={cn('h-4 w-4 shrink-0', !isActive && config.color)}
              />
              <span className="min-w-0 flex-1 truncate whitespace-nowrap">{config.name}</span>
              <span className="shrink-0 font-mono text-xs tabular-nums opacity-80">{count}</span>
              {isActive && leagues.length > 0 && <ChevronDown className="h-3.5 w-3.5 shrink-0" />}
            </button>

            {/* Leagues of the selected sport */}
            {isActive && leagues.length > 0 && (
              <ul className="mt-0.5 mb-1 space-y-0.5 border-l border-border pl-2 ml-3">
                {activeLeague && (
                  <li>
                    <button
                      onClick={() => { setLeague(null); onNavigate?.() }}
                      className="flex w-full items-center gap-1 rounded px-2 py-1 text-left text-xs text-primary hover:bg-panel-hover"
                    >
                      <X className="h-3 w-3" />
                      Show all leagues
                    </button>
                  </li>
                )}
                {leagues.map(([league, count]) => (
                  <li key={league}>
                    <button
                      onClick={() => { setLeague(league); onNavigate?.() }}
                      title={league}
                      className={cn(
                        'flex w-full items-center gap-2 rounded px-2 py-1 text-left text-xs transition-colors',
                        activeLeague === league
                          ? 'bg-accent text-accent-foreground font-semibold'
                          : 'text-muted-foreground hover:bg-panel-hover hover:text-foreground',
                      )}
                    >
                      <span className="flex-1 truncate">{league}</span>
                      <span className="tabular-nums opacity-70">{count}</span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        )
      })}

      {sports.length === 0 && (
        <p className="px-2 py-4 text-xs text-muted-foreground">
          No events for the selected day.
        </p>
      )}
    </nav>
  )
}
