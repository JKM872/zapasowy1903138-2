// ============================================================================
// LiveHeartbeatBar – Global top live telemetry bar across every page
// ============================================================================
'use client'

import { useEffect, useState } from 'react'
import Link from 'next/link'
import { useQuery } from '@tanstack/react-query'
import { Activity, Clock } from 'lucide-react'
import { getHeartbeat } from '@/lib/api'
import { getLocalTimezoneLabel } from '@/lib/format'
import { useIsClient } from '@/components/shared/LocalTime'

function formatRelativeAgo(iso: string | undefined, nowMs: number): string {
  if (!iso) return 'recently'
  const ts = new Date(iso).getTime()
  if (Number.isNaN(ts)) return 'recently'
  const diffMin = Math.max(0, Math.floor((nowMs - ts) / 60_000))
  if (diffMin < 1) return 'just now'
  if (diffMin < 60) return `${diffMin}m ago`
  const h = Math.floor(diffMin / 60)
  const m = diffMin % 60
  return m > 0 ? `${h}h ${m}m ago` : `${h}h ago`
}

export function LiveHeartbeatBar() {
  const isClient = useIsClient()
  const [nowMs, setNowMs] = useState<number>(() => Date.now())

  useEffect(() => {
    const id = setInterval(() => setNowMs(Date.now()), 30_000)
    return () => clearInterval(id)
  }, [])

  const { data } = useQuery({
    queryKey: ['heartbeat'],
    queryFn: getHeartbeat,
    staleTime: 60_000,
    refetchInterval: 120_000,
  })

  if (!data) return null

  const ago = isClient ? formatRelativeAgo(data.updatedAt, nowMs) : 'recently'
  const tz = isClient ? getLocalTimezoneLabel() : null

  return (
    <div
      translate="no"
      className="notranslate border-b border-border bg-surface-lowest px-2.5 py-1.5 text-[11px] sm:px-5"
      role="status"
      aria-label="Live feed heartbeat"
    >
      <div className="mx-auto flex flex-wrap items-center gap-x-2.5 gap-y-1 font-medium tabular-nums text-muted-foreground">
        <Link
          href="/live"
          className="inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded bg-live-solid px-1.5 py-0.5 font-mono text-[10px] font-bold tracking-wide text-white hover:bg-red-700"
        >
          <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-white" />
          <span className="sm:hidden">LIVE</span>
          <span className="hidden sm:inline">LIVE MATCHES</span>
        </Link>
        <span className="inline-flex items-center gap-1">
          <Activity className="h-3 w-3 text-ev-solid" />
          Updated <b className="text-foreground">{ago}</b>
        </span>
        <span className="hidden md:inline">
          · <b className="text-foreground">{data.matchCount.toLocaleString('en-US')}</b> matches across{' '}
          <b className="text-foreground">{data.sportCount}</b> sports
        </span>
        <Link
          href="/dropping-odds"
          className="inline-flex items-center gap-1 rounded border border-gold-solid/50 bg-gold-tint px-1.5 py-0 font-mono text-[10px] font-bold text-on-gold-tint hover:opacity-90"
        >
          <span>{data.droppingOddsCount.toLocaleString('en-US')} drops</span>
        </Link>
        <span className="hidden items-center gap-1.5 rounded border border-ev-solid/50 bg-ev-tint/60 px-2 py-0 font-mono text-[10px] font-semibold text-on-ev-tint xl:inline-flex">
          <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
          Livesport · ESPN · NHL · MLB · Failover Active
        </span>
        {tz && (
          <span
            className="hidden items-center gap-1 lg:ml-auto lg:inline-flex text-muted-foreground"
            title={`All kickoff times automatically match your local browser timezone (${tz})`}
          >
            <Clock className="h-3 w-3 text-cobalt-solid" />
            Local time (<b className="text-foreground">{tz}</b>)
          </span>
        )}
      </div>
    </div>
  )
}
