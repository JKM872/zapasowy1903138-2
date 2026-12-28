// ============================================================================
// LeagueLogo – Official competition crest or clean country/league monogram
// ============================================================================
'use client'

import { useState } from 'react'
import { Shield, Trophy } from 'lucide-react'
import { cn } from '@/lib/utils'
import { MediaCredit } from '@/components/match/TeamLogo'
import type { MediaInfo } from '@/lib/types'

type Size = 'xs' | 'sm' | 'md' | 'lg'

const SIZES: Record<Size, string> = {
  xs: 'h-4 w-4 text-[7px]',
  sm: 'h-5 w-5 text-[8px]',
  md: 'h-7 w-7 text-[10px]',
  lg: 'h-9 w-9 text-xs',
}

const ICON_SIZES: Record<Size, string> = {
  xs: 'h-2 w-2',
  sm: 'h-2.5 w-2.5',
  md: 'h-3 w-3',
  lg: 'h-3.5 w-3.5',
}

const GENERIC_REGIONS = new Set(['world', 'europe', 'international', 'intl', 'africa', 'asia', 'south america', 'north & central america', ''])

function getCompetitionMonogram(league?: string | null, country?: string | null): string {
  const cleanLeague = String(league || '').replace(/[^A-Za-z0-9\s]/g, ' ').trim()
  const leagueWords = cleanLeague.split(/\s+/).filter(Boolean)
  const cleanCountry = String(country || '').trim()
  const countryLow = cleanCountry.toLowerCase()

  if (leagueWords.length === 1 && leagueWords[0].length <= 3) {
    return leagueWords[0].slice(0, 3).toUpperCase()
  }
  if (!GENERIC_REGIONS.has(countryLow) && cleanCountry.length >= 2) {
    return cleanCountry.slice(0, 2).toUpperCase()
  }
  if (leagueWords.length >= 2) {
    return (leagueWords[0][0] + leagueWords[1][0]).toUpperCase()
  }
  if (leagueWords.length === 1) {
    return leagueWords[0].slice(0, 2).toUpperCase()
  }
  return 'LG'
}

interface Props {
  league: string
  country?: string | null
  sport?: string | null
  category?: 'league' | 'cup' | string | null
  media?: MediaInfo | null
  logoUrl?: string | null
  size?: Size
  className?: string
}

export function LeagueLogo({
  league,
  country,
  category,
  media,
  logoUrl,
  size = 'sm',
  className,
}: Props) {
  const src = media?.url || logoUrl || null
  const [failedUrl, setFailedUrl] = useState<string | null>(null)
  const isCup = String(category || '').toLowerCase() === 'cup'
  const sizeClass = SIZES[size]
  const label = [country, league].filter(Boolean).join(' · ') || 'Competition'

  if (src && failedUrl !== src) {
    return (
      <span className={cn('relative inline-flex shrink-0 align-middle', sizeClass, className)}>
        <span
          className="flex h-full w-full items-center justify-center overflow-hidden rounded-md bg-white/95 dark:bg-zinc-100/95 ring-1 ring-border"
          title={label}
        >
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src={src}
            alt={`${league} logo`}
            className="h-full w-full object-contain p-[1.5px]"
            onError={() => setFailedUrl(src)}
            loading="lazy"
            referrerPolicy="no-referrer"
          />
        </span>
        <MediaCredit media={media?.url === src ? media : null} large={size === 'lg'} />
      </span>
    )
  }

  const monogram = getCompetitionMonogram(league, country)
  const CategoryGlyph = isCup ? Trophy : Shield

  return (
    <span
      className={cn(
        'relative inline-flex shrink-0 items-center justify-center rounded-md border font-bold tracking-tight select-none align-middle',
        sizeClass,
        isCup
          ? 'border-amber-500/45 bg-gradient-to-br from-amber-500/20 to-orange-500/15 text-amber-700 dark:text-amber-300'
          : 'border-emerald-500/45 bg-gradient-to-br from-emerald-500/20 to-sky-500/15 text-emerald-700 dark:text-emerald-300',
        className,
      )}
      title={label}
      role="img"
      aria-label={`${label} emblem`}
    >
      <span className="leading-none">{monogram}</span>
      {size !== 'xs' && (
        <CategoryGlyph
          className={cn(
            'pointer-events-none absolute -bottom-1 -right-1 rounded-full bg-background p-[1px]',
            ICON_SIZES[size],
            isCup ? 'text-amber-500' : 'text-emerald-500',
          )}
          aria-hidden="true"
        />
      )}
    </span>
  )
}
