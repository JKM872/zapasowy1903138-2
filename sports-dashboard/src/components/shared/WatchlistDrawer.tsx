// ============================================================================
// WatchlistDrawer – slide-over drawer for bookmarked interesting matches
// ============================================================================
'use client'

import { useState } from 'react'
import Link from 'next/link'
import { Bookmark, Trash2, TicketPlus, X } from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { Input } from '@/components/ui/input'
import {
  Sheet, SheetContent, SheetHeader, SheetTitle, SheetTrigger,
} from '@/components/ui/sheet'
import { SportIcon } from '@/components/shared/SportIcon'
import { LocalTime } from '@/components/shared/LocalTime'
import { useOddsFormat } from '@/store/oddsFormatStore'
import { teamHref } from '@/lib/api'
import { useWatchlistStore, type WatchlistItem } from '@/store/watchlistStore'
import { useAuthStore } from '@/store/authStore'
import { useCreateBet } from '@/hooks/useMatches'
import { AuthDialog } from '@/components/auth/AuthDialog'

export function WatchlistDrawer() {
  const { items, remove, updateNote, clear } = useWatchlistStore()
  const { fmtOdds } = useOddsFormat()
  const user = useAuthStore((s) => s.user)
  const createBet = useCreateBet()
  const [open, setOpen] = useState(false)
  const [authOpen, setAuthOpen] = useState(false)

  const moveToMyPicks = (item: WatchlistItem) => {
    if (!user) {
      setAuthOpen(true)
      return
    }
    const sel = item.pickLabel ? item.pickLabel.toUpperCase() : '1'
    const odds = item.pickOdds ?? item.odds?.home ?? 1.85
    createBet.mutate(
      {
        home_team: item.homeTeam,
        away_team: item.awayTeam,
        match_date: item.date || new Date().toISOString().slice(0, 10),
        match_time: item.time ?? undefined,
        sport: item.sport,
        league: item.league ?? undefined,
        bet_selection: sel,
        odds_at_bet: odds,
        stake: 10,
      },
      {
        onSuccess: () => {
          toast.success(`Added ${item.homeTeam} vs ${item.awayTeam} (${sel}) to My Picks`)
        },
        onError: (err) => {
          toast.error((err as Error)?.message ?? 'Could not add to My Picks')
        },
      },
    )
  }

  return (
    <>
      <Sheet open={open} onOpenChange={setOpen}>
        <SheetTrigger asChild>
          <Button
            variant="ghost"
            size="icon"
            className="relative shrink-0"
            title={`Saved matches (${items.length})`}
            aria-label={`Saved matches (${items.length})`}
          >
            <Bookmark className={items.length > 0 ? 'h-4 w-4 text-amber-500 fill-amber-500/30' : 'h-4 w-4'} />
            {items.length > 0 && (
              <span className="absolute -top-0.5 -right-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-amber-500 px-1 text-[9px] font-bold text-black">
                {items.length > 99 ? '99+' : items.length}
              </span>
            )}
          </Button>
        </SheetTrigger>
        <SheetContent side="right" className="w-[340px] sm:w-[420px] flex flex-col px-4">
          <SheetHeader className="pb-2 border-b">
            <div className="flex items-center justify-between pr-6">
              <SheetTitle className="flex items-center gap-2 text-base">
                <Bookmark className="h-4 w-4 text-amber-500 fill-amber-500" />
                Saved Matches ({items.length})
              </SheetTitle>
              {items.length > 0 && (
                <Button
                  variant="ghost"
                  size="sm"
                  className="h-7 px-2 text-xs text-muted-foreground"
                  onClick={() => {
                    clear()
                    toast.info('Watchlist cleared')
                  }}
                >
                  <X className="h-3 w-3 mr-1" /> Clear all
                </Button>
              )}
            </div>
          </SheetHeader>

          <div className="flex-1 overflow-y-auto py-3 space-y-2.5">
            {items.length === 0 ? (
              <div className="rounded-xl border border-dashed p-8 text-center space-y-2 mt-6">
                <Bookmark className="h-7 w-7 text-muted-foreground mx-auto" />
                <p className="text-sm font-medium">No saved matches yet</p>
                <p className="text-xs text-muted-foreground leading-relaxed">
                  Tap the bookmark icon on any match or Lines &amp; Totals card to keep track
                  of interesting fixtures without placing a coupon yet.
                </p>
              </div>
            ) : (
              items.map((item) => (
                <div key={item.key} className="rounded-lg border bg-card p-3 space-y-2 text-xs">
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex items-center gap-1.5 text-muted-foreground min-w-0">
                      <SportIcon sport={item.sport} colored className="h-3.5 w-3.5 shrink-0" />
                      <span className="truncate">{item.league || item.sport}</span>
                      <span>·</span>
                      <span className="shrink-0 tabular-nums">
                        {item.date}{item.time ? <> <LocalTime date={item.date} time={item.time} /></> : ''}
                      </span>
                    </div>
                    <Button
                      variant="ghost"
                      size="icon"
                      className="h-6 w-6 shrink-0 text-muted-foreground hover:text-destructive"
                      onClick={() => remove(item.key)}
                      title="Remove from watchlist"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </Button>
                  </div>

                  <div className="font-semibold text-sm flex flex-wrap items-center gap-1.5">
                    <Link
                      href={teamHref(item.homeTeam, item.sport)}
                      rel="nofollow"
                      onClick={() => setOpen(false)}
                      className="hover:text-primary hover:underline"
                    >
                      {item.homeTeam}
                    </Link>
                    <span className="text-muted-foreground font-normal text-xs">vs</span>
                    <Link
                      href={teamHref(item.awayTeam, item.sport)}
                      rel="nofollow"
                      onClick={() => setOpen(false)}
                      className="hover:text-primary hover:underline"
                    >
                      {item.awayTeam}
                    </Link>
                    {item.grade && (
                      <Badge variant={item.grade === 'A' ? 'default' : 'secondary'} className="text-[10px] h-4 px-1.5">
                        {item.grade}
                      </Badge>
                    )}
                  </div>

                  {/* Odds / Pick snapshot */}
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-1.5 tabular-nums text-[11px] text-muted-foreground">
                      {item.pickLabel ? (
                        <Badge variant="outline" className="font-mono text-[10px] h-5">
                          {item.pickLabel}{item.pickOdds ? ` @ ${fmtOdds(item.pickOdds)}` : ''}
                        </Badge>
                      ) : item.odds && (item.odds.home || item.odds.away) ? (
                        <span>
                          1: <b className="text-foreground">{item.odds.home ? fmtOdds(item.odds.home) : '-'}</b>
                          {item.odds.draw != null && <> · X: <b className="text-foreground">{fmtOdds(item.odds.draw)}</b></>}
                          {' '}· 2: <b className="text-foreground">{item.odds.away ? fmtOdds(item.odds.away) : '-'}</b>
                        </span>
                      ) : null}
                    </div>
                    <Button
                      variant="outline"
                      size="sm"
                      className="h-6 px-2 text-[11px] gap-1"
                      onClick={() => moveToMyPicks(item)}
                      disabled={createBet.isPending}
                      title="Track as a coupon in My Picks"
                    >
                      <TicketPlus className="h-3 w-3" /> Track pick
                    </Button>
                  </div>

                  {/* Optional quick personal note */}
                  <Input
                    value={item.note ?? ''}
                    onChange={(e) => updateNote(item.key, e.target.value)}
                    placeholder="Add quick note (e.g. wait for lineups)..."
                    className="h-7 text-[11px] bg-muted/30"
                  />
                </div>
              ))
            )}
          </div>
        </SheetContent>
      </Sheet>
      <AuthDialog open={authOpen} onOpenChange={setAuthOpen} />
    </>
  )
}
