// ============================================================================
// MatchHeaderHero – responsive header: logos/photos, kick-off or live score, pick
// ============================================================================
'use client'
import Link from 'next/link'
import { Lock, Radio } from 'lucide-react'
import { PREDICTION_LABELS } from '@/lib/constants'
import { formatMatchDate } from '@/lib/format'
import { LocalTime } from '@/components/shared/LocalTime'
import { useOddsFormat } from '@/store/oddsFormatStore'
import { normalizeOutcome } from '@/lib/probability'
import { SideAvatar } from './SideAvatar'
import { RecommendationBadge } from './RecommendationBadge'
import { RadialProgress } from '@/components/charts/RadialProgress'
import { FormTimeline } from '@/components/charts/FormTimeline'
import { teamHref } from '@/lib/api'
import type { LiveScore, Match } from '@/lib/types'

/** Same pick source as the board row, so the match view never disagrees with it. */
function ourPick(match: Match): string | null {
  const sH = match.sofascore?.home ?? 0
  const sD = match.sofascore?.draw ?? 0
  const sA = match.sofascore?.away ?? 0
  const sMax = Math.max(sH, sD, sA)
  const sofa = sMax > 0 ? (sMax === sH ? '1' : sMax === sD ? 'X' : '2') : null
  return normalizeOutcome(match.scoring?.pick ?? match.forebet?.prediction ?? sofa ?? null)
}

function pickOdds(match: Match, pick: string | null): number | null {
  if (!pick || !match.odds) return null
  if (pick === '1') return match.odds.home ?? null
  if (pick === 'X') return match.odds.draw ?? null
  if (pick === '2') return match.odds.away ?? null
  return null
}

export function MatchHeaderHero({
  match,
  conf,
  liveScore,
}: {
  match: Match
  conf: number
  liveScore?: LiveScore | null
}) {
  const { fmtOdds } = useOddsFormat()
  const pick = match.locked ? null : ourPick(match)
  const odds = pickOdds(match, pick)
  const pickName =
    pick === '1' ? match.homeTeam : pick === '2' ? match.awayTeam : null
  const isLive = liveScore?.status === 'live' || liveScore?.status === 'halftime'
  const isFinished = liveScore?.status === 'finished'
  const showScore = Boolean(liveScore && (isLive || isFinished))

  const side = (s: 'home' | 'away') => {
    const name = s === 'home' ? match.homeTeam : match.awayTeam
    const form = s === 'home' ? match.homeForm : match.awayForm
    return (
      <div className="flex min-w-0 flex-col items-center gap-1.5 sm:gap-2">
        <div className="sm:hidden">
          <SideAvatar match={match} side={s} size="lg" />
        </div>
        <div className="hidden sm:block">
          <SideAvatar match={match} side={s} size="xl" />
        </div>
        <Link
          href={teamHref(name, match.sport)}
          rel="nofollow"
          className="max-w-full break-words text-center text-xs font-bold leading-tight hover:text-primary hover:underline sm:text-sm"
          title={`Team history: ${name}`}
        >
          {name}
        </Link>
        {form?.length > 0 && <FormTimeline form={form} teamName={name} maxItems={5} />}
      </div>
    )
  }

  return (
    <div className="py-2 sm:py-3">
      <div className="grid grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)] items-start gap-2 sm:gap-4">
        {side('home')}
        <div className="flex shrink-0 flex-col items-center gap-1 px-1 sm:px-3">
          {showScore && liveScore ? (
            <>
              <span className="inline-flex items-center gap-1 rounded bg-live-solid px-2 py-0.5 font-mono text-[10px] font-bold uppercase tracking-wide text-white">
                {isLive && <Radio className="h-3 w-3 animate-pulse" />}
                {isLive
                  ? `${liveScore.minute || liveScore.time || 'LIVE'}${liveScore.minute && /^\d+$/.test(liveScore.minute) ? "'" : ''}`
                  : 'FT'}
              </span>
              <span className="font-mono text-2xl font-extrabold tabular-nums leading-none sm:text-3xl">
                {liveScore.homeScore} : {liveScore.awayScore}
              </span>
            </>
          ) : (
            <span className="text-xl font-bold tabular-nums leading-none sm:text-2xl">
              <LocalTime date={match.date} time={match.time} />
            </span>
          )}
          {match.date && (
            <span className="text-[10px] text-muted-foreground sm:text-[11px]">{formatMatchDate(match.date)}</span>
          )}
          {conf > 0 && <RadialProgress value={conf} size={50} strokeWidth={4} label="conf" />}
          <RecommendationBadge recommendation={match.gemini?.recommendation} size="sm" />
        </div>
        {side('away')}
      </div>

      <div className="mt-3 flex flex-wrap items-center justify-center gap-x-3 gap-y-1.5 text-xs">
        {match.locked ? (
          <Link
            href="/pricing"
            className="inline-flex items-center gap-1 rounded border border-gold-solid bg-gold-tint px-2.5 py-0.5 font-bold text-on-gold-tint hover:bg-gold-solid hover:text-white"
          >
            <Lock className="h-3 w-3" /> Pick locked (PicklyPro Pass)
          </Link>
        ) : pick ? (
          <span className="inline-flex max-w-full flex-wrap items-center justify-center gap-1.5 rounded border border-ev-solid/60 bg-ev-tint px-2.5 py-0.5 font-mono">
            <span className="text-on-ev-tint/80">Our pick:</span>
            <span className="font-bold text-on-ev-tint break-words">
              {pickName ?? (PREDICTION_LABELS[pick] ?? pick)}
            </span>
            {odds != null && (
              <span className="font-bold tabular-nums text-on-ev-tint">@ {fmtOdds(odds)}</span>
            )}
          </span>
        ) : null}
      </div>
    </div>
  )
}
