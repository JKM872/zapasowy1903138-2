// ============================================================================
// LocalTime – Hydration-safe browser-local kickoff time + optional countdown
// ============================================================================
'use client'

import { useSyncExternalStore } from 'react'
import { cn } from '@/lib/utils'
import {
  formatCountdown,
  formatLocalKickoff,
  formatMatchTime,
  getLocalTimezoneLabel,
  parseSourceKickoff,
} from '@/lib/format'

const noopSubscribe = () => () => {}

export function useIsClient(): boolean {
  return useSyncExternalStore(
    noopSubscribe,
    () => true,
    () => false,
  )
}

export function LocalTime({
  date,
  time,
  iso,
  includeWeekday = false,
  showCountdown = false,
  className,
}: {
  date?: string | null
  time?: string | null
  iso?: string | null
  includeWeekday?: boolean
  showCountdown?: boolean
  className?: string
}) {
  const isClient = useIsClient()

  if (!isClient) {
    return (
      <span className={cn('tabular-nums', className)}>
        {time ? formatMatchTime(time) : date || '--:--'}
      </span>
    )
  }

  const label = formatLocalKickoff({ date, time, iso, includeWeekday })
  const target = parseSourceKickoff(date, time, iso)
  const countdown = showCountdown ? formatCountdown(target) : null
  const tz = getLocalTimezoneLabel()

  return (
    <span
      className={cn('inline-flex items-center gap-1.5 tabular-nums', className)}
      title={target ? `${target.toLocaleString()} (${tz})` : undefined}
    >
      <span>{label}</span>
      {countdown && (
        <span className="rounded bg-muted px-1 py-0.5 text-[10px] font-medium text-muted-foreground">
          {countdown}
        </span>
      )}
    </span>
  )
}
