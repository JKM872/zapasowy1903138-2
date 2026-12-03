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
    <div className={cn('w-full border-b border-border bg-card', className)}>
      <div className="flex items-center gap-1.5 overflow-x-auto px-2 py-1.5 scrollbar-none">
        <button
          onClick={() => setSport('all')}
          className={cn(
            'flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-md px-3 py-1.5 text-xs font-medium transition-colors sm:text-sm',
            activeSport === 'all'
              ? 'bg-primary text-primary-foreground'
              : 'text-muted-foreground hover:bg-accent hover:text-foreground',
          )}
        >
          All
          <span className="text-[10px] tabular-nums opacity-70">{allCount}</span>
        </button>

        {sports.map(({ config, count }) => {
          const isActive = activeSport === config.id
          return (
            <button
              key={config.id}
              onClick={() => setSport(config.id as Sport)}
              className={cn(
                'flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-md px-3 py-1.5 text-xs font-medium transition-colors sm:text-sm',
                isActive
                  ? 'bg-primary text-primary-foreground'
                  : 'text-muted-foreground hover:bg-accent hover:text-foreground',
              )}
            >
              <SportIcon
                sport={config.id}
                className={cn('h-4 w-4', !isActive && config.color)}
              />
              <span>{config.name}</span>
              <span className="text-[10px] tabular-nums opacity-70">{count}</span>
            </button>
          )
        })}
      </div>
    </div>
  )
}
