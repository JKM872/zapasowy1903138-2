// ============================================================================
// SportTabs – horizontal sport navigation (mobile; desktop uses the sidebar)
// ============================================================================
'use client'

import { cn } from '@/lib/utils'
import { sportsFromCounts } from '@/lib/constants'
import { SportIcon } from '@/components/shared/SportIcon'
import { useFilterStore } from '@/store/filterStore'
import type { Sport } from '@/lib/types'

interface Props {
  sportCounts?: Record<string, number>
  className?: string
}

export function SportTabs({ sportCounts = {}, className }: Props) {
  const { sport: activeSport, setSport } = useFilterStore()

  // Built from the counts the API returned, so the per-sport numbers always add
  // up to the total. A hardcoded list is what left baseball out of the tabs.
  const sports = sportsFromCounts(sportCounts)
  const allCount = Object.values(sportCounts).reduce((a, b) => a + b, 0)

  return (
    <div className={cn('w-full border-b border-border bg-surface-lowest', className)}>
      <div className="flex flex-nowrap items-center gap-1.5 overflow-x-auto px-2 py-2 scrollbar-none">
        <button
          type="button"
          onClick={() => setSport('all')}
          className={cn(
            'inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-md border px-2.5 py-1.5 text-xs font-semibold transition-colors',
            activeSport === 'all'
              ? 'border-ev-solid bg-ev-tint text-on-ev-tint'
              : 'border-border bg-panel text-muted-foreground hover:bg-panel-hover hover:text-foreground',
          )}
        >
          <span className={cn('h-2 w-2 shrink-0 rounded-full', activeSport === 'all' ? 'bg-ev-solid' : 'bg-cobalt-solid')} />
          <span>All</span>
          <span className="shrink-0 font-mono text-[10px] tabular-nums opacity-80">{allCount}</span>
        </button>

        {sports.map(({ config, count }) => {
          const isActive = activeSport === config.id
          return (
            <button
              key={config.id}
              type="button"
              onClick={() => setSport(config.id as Sport)}
              className={cn(
                'inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-md border px-2.5 py-1.5 text-xs font-semibold transition-colors',
                isActive
                  ? 'border-primary bg-primary text-primary-foreground'
                  : 'border-border bg-panel text-muted-foreground hover:bg-panel-hover hover:text-foreground',
              )}
            >
              <span className={cn('h-2 w-2 shrink-0 rounded-full', isActive ? 'bg-white' : config.dotBg)} />
              <SportIcon
                sport={config.id}
                className={cn('h-3.5 w-3.5 shrink-0', !isActive && config.color)}
              />
              <span>{config.name}</span>
              <span className="shrink-0 font-mono text-[10px] tabular-nums opacity-80">{count}</span>
            </button>
          )
        })}
      </div>
    </div>
  )
}
