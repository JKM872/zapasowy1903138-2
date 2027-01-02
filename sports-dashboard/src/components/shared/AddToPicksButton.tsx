// ============================================================================
// AddToPicksButton – 1-click "Save to My Picks" action for any match or pick
// ============================================================================
'use client'

import { useEffect, useState } from 'react'
import { Check, Loader2, TicketPlus } from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { useAuthStore } from '@/store/authStore'
import { useLang } from '@/store/languageStore'
import { useCreateBet } from '@/hooks/useMatches'
import { AuthDialog } from '@/components/auth/AuthDialog'

const OU_RE = /^(O|U|OVER|UNDER)\s*(\d+(?:\.\d+)?)(?:\s+(GOALS?|POINTS?|PTS|SETS?))?$/i

/** Normalize display labels (e.g. "home", team name, "O2.5") into valid API market selections. */
export function normalizePickSelection(
  rawSelection: string | null | undefined,
  homeTeam = '',
  awayTeam = '',
): string {
  const s = (rawSelection ?? '').trim().replace(/\s+/g, ' ')
  if (!s) return '1'
  const up = s.toUpperCase()
  const h = homeTeam.trim().replace(/\s+/g, ' ').toUpperCase()
  const a = awayTeam.trim().replace(/\s+/g, ' ').toUpperCase()

  if (h && up === h) return '1'
  if (a && up === a) return '2'
  if (up === '1' || up === 'HOME' || up === 'H' || up === 'HOME WIN') return '1'
  if (up === '2' || up === 'AWAY' || up === 'A' || up === 'AWAY WIN') return '2'
  if (up === 'X' || up === 'DRAW' || up === 'D') return 'X'
  if (up === '1X' || up === 'X2' || up === '12') return up
  if (up === 'BTTS YES' || up === 'BTTS' || up === 'GG' || up === 'YES') return 'BTTS YES'
  if (up === 'BTTS NO' || up === 'NG' || up === 'NO') return 'BTTS NO'

  const m = up.match(OU_RE)
  if (m) {
    const side = m[1] === 'O' || m[1] === 'OVER' ? 'OVER' : 'UNDER'
    const unit = (m[3] || '').toUpperCase()
    return unit.startsWith('SET') ? `${side} ${m[2]} SETS` : `${side} ${m[2]}`
  }
  return up
}

export interface AddToPicksButtonProps {
  homeTeam: string
  awayTeam: string
  matchDate?: string | null
  matchTime?: string | null
  sport?: string | null
  league?: string | null
  selection: string
  odds?: number | null
  notes?: string
  compact?: boolean
  label?: string
  className?: string
  onNeedAuth?: () => void
}

export function AddToPicksButton({
  homeTeam,
  awayTeam,
  matchDate,
  matchTime,
  sport,
  league,
  selection,
  odds,
  notes,
  compact = false,
  label,
  className,
  onNeedAuth,
}: AddToPicksButtonProps) {
  const user = useAuthStore((s) => s.user)
  const { t } = useLang()
  const createBet = useCreateBet()
  const [saved, setSaved] = useState(false)
  const [authOpen, setAuthOpen] = useState(false)

  useEffect(() => {
    setSaved(false)
  }, [homeTeam, awayTeam, selection, matchDate])

  if (!homeTeam || !awayTeam) return null

  const normalizedSelection = normalizePickSelection(selection, homeTeam, awayTeam)
  const safeOdds = typeof odds === 'number' && Number.isFinite(odds) && odds >= 1.01 ? odds : 1.85
  const safeDate = (matchDate || new Date().toISOString()).slice(0, 10)

  const handleClick = (e: React.MouseEvent) => {
    e.stopPropagation()
    if (!user) {
      if (onNeedAuth) {
        onNeedAuth()
      } else {
        setAuthOpen(true)
      }
      return
    }
    if (createBet.isPending || saved) return

    createBet.mutate(
      {
        home_team: homeTeam,
        away_team: awayTeam,
        match_date: safeDate,
        match_time: matchTime || undefined,
        sport: sport || 'football',
        league: league || undefined,
        bet_selection: normalizedSelection,
        odds_at_bet: safeOdds,
        stake: 10,
        notes,
      },
      {
        onSuccess: () => {
          setSaved(true)
          toast.success(
            t(
              `Dodano do Moich Typów: ${homeTeam} vs ${awayTeam} (${normalizedSelection})`,
              `Added to My Picks: ${homeTeam} vs ${awayTeam} (${normalizedSelection})`,
            ),
          )
        },
        onError: (err) => {
          toast.error(err instanceof Error ? err.message : t('Nie udało się zapisać typu', 'Could not save pick'))
        },
      },
    )
  }

  return (
    <>
      <Button
        type="button"
        variant={saved ? 'secondary' : 'outline'}
        size="sm"
        disabled={createBet.isPending}
        onClick={handleClick}
        title={
          saved
            ? t('Zapisano w Moich Typach', 'Saved in My Picks')
            : t(
                `Zapisz ${normalizedSelection} @ ${safeOdds.toFixed(2)} do Moich Typów`,
                `Save ${normalizedSelection} @ ${safeOdds.toFixed(2)} to My Picks`,
              )
        }
        className={cn(
          compact ? 'h-7 px-2 text-[11px] gap-1' : 'h-7 px-2.5 text-xs gap-1.5',
          saved
            ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-500'
            : 'hover:border-primary/50 hover:text-primary',
          className,
        )}
      >
        {createBet.isPending ? (
          <Loader2 className="h-3 w-3 animate-spin" />
        ) : saved ? (
          <Check className="h-3 w-3" />
        ) : (
          <TicketPlus className="h-3 w-3" />
        )}
        <span>
          {saved
            ? t('Dodano', 'Added')
            : (label ?? (compact ? t('Dodaj typ', 'My Picks') : t('Dodaj do Moich Typów', 'Add to My Picks')))}
        </span>
      </Button>
      {!onNeedAuth && authOpen && (
        <AuthDialog open={authOpen} onOpenChange={setAuthOpen} />
      )}
    </>
  )
}
