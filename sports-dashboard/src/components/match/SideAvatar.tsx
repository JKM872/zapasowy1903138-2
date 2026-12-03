// ============================================================================
// SideAvatar & EntityAvatar – round logo / player photo for any team or player.
// Wraps TeamLogo for team sports; for individual sports (tennis, table tennis)
// renders a player avatar circle (photo when the API sends one, else initials).
// ============================================================================
'use client'
import { useState } from 'react'
import { cn } from '@/lib/utils'
import { getTeamInitials, getTeamColor } from '@/lib/team-logos'
import { TeamLogo, MediaCredit } from './TeamLogo'
import type { Match, MediaInfo, Sport } from '@/lib/types'

type Size = 'xs' | 'sm' | 'md' | 'lg' | 'xl'

const INDIVIDUAL_SPORTS: readonly string[] = ['tennis', 'table_tennis', 'table-tennis']

/** Fixed pixel boxes, so images never shift the layout while loading. */
const PX: Record<Size, number> = { xs: 20, sm: 28, md: 36, lg: 48, xl: 64 }
const TEXT: Record<Size, string> = {
  xs: 'text-[8px]', sm: 'text-[10px]', md: 'text-xs', lg: 'text-sm', xl: 'text-base',
}

export function isIndividualSport(sport: Sport | string | undefined): boolean {
  return Boolean(sport && INDIVIDUAL_SPORTS.includes(String(sport).toLowerCase()))
}

interface EntityProps {
  name: string
  sport?: Sport | string
  media?: MediaInfo | null
  url?: string | null
  size?: Size
  className?: string
}

/** Standalone avatar for a team or player on any page (TOP, Fan, Weekend, Dropping, Team). */
export function EntityAvatar({ name, sport, media, url, size = 'xs', className }: EntityProps) {
  if (!isIndividualSport(sport)) {
    return (
      <TeamLogo
        name={name}
        size={size}
        media={media}
        badgeUrl={url || undefined}
        className={cn('ring-1 ring-border', className)}
      />
    )
  }
  return (
    <PlayerAvatar
      name={name}
      url={media?.url || url || undefined}
      media={media}
      size={size}
      className={className}
    />
  )
}

interface Props {
  match: Match
  side: 'home' | 'away'
  size?: Size
  className?: string
}

export function SideAvatar({ match, side, size = 'sm', className }: Props) {
  const name = side === 'home' ? match.homeTeam : match.awayTeam
  const logo = side === 'home' ? match.homeLogo : match.awayLogo
  const photo = side === 'home' ? match.homePhoto : match.awayPhoto
  const media = side === 'home' ? match.homeMedia : match.awayMedia

  return (
    <EntityAvatar
      name={name}
      sport={match.sport}
      media={media}
      url={photo || logo}
      size={size}
      className={className}
    />
  )
}

function PlayerAvatar({
  name, url, media, size, className,
}: { name: string; url?: string; media?: MediaInfo | null; size: Size; className?: string }) {
  const [failedUrl, setFailedUrl] = useState<string | null>(null)
  const px = PX[size]
  const box = cn(
    'relative shrink-0 overflow-hidden rounded-full ring-1 ring-border',
    className,
  )
  if (url && failedUrl !== url) {
    return (
      <div className="relative inline-flex shrink-0 align-middle" style={{ width: px, height: px }}>
        <div className={cn(box, 'bg-muted')} style={{ width: px, height: px }}>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src={url}
            alt={name}
            width={px}
            height={px}
            loading="lazy"
            referrerPolicy="no-referrer"
            className="h-full w-full object-cover object-top"
            onError={() => setFailedUrl(url)}
          />
        </div>
        <MediaCredit media={media?.url === url ? media : null} large={size === 'lg' || size === 'xl'} />
      </div>
    )
  }
  // Initials on a tinted circle with a ring, styled as a person avatar.
  return (
    <div
      className={cn(box, 'inline-flex items-center justify-center font-bold text-white select-none align-middle', TEXT[size])}
      style={{ width: px, height: px, backgroundColor: getTeamColor(name) }}
      title={name}
      role="img"
      aria-label={name}
    >
      {getTeamInitials(name)}
    </div>
  )
}
