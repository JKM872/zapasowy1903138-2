// ============================================================================
// My Picks Page – personal coupon tracker & auto/manual settlement
// ============================================================================
'use client'

import { useState, useEffect, useMemo, useRef } from 'react'
import {
  Plus, Trash2, TrendingUp, TrendingDown, Minus, Loader2, AlertCircle,
  LogIn, Target, Check, X, Ban, RefreshCw, Calculator, CheckCircle2,
} from 'lucide-react'
import { toast } from 'sonner'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger,
} from '@/components/ui/dialog'
import { Badge } from '@/components/ui/badge'
import { Progress } from '@/components/ui/progress'
import { cn } from '@/lib/utils'
import {
  useBets, useBetStats, useCreateBet, useDeleteBet, useSettleBet, useAutoSettleBets,
} from '@/hooks/useMatches'
import { useAuthStore } from '@/store/authStore'
import { useOddsFormat } from '@/store/oddsFormatStore'
import { useLang } from '@/store/languageStore'
import { AuthDialog } from '@/components/auth/AuthDialog'
import { EntityAvatar } from '@/components/match/SideAvatar'
import type { ApiBet } from '@/lib/api'

const SPORTS = [
  { value: 'football', labelEn: 'Football', labelPl: 'Piłka' },
  { value: 'basketball', labelEn: 'Basketball', labelPl: 'Kosz' },
  { value: 'hockey', labelEn: 'Hockey', labelPl: 'Hokej' },
  { value: 'tennis', labelEn: 'Tennis', labelPl: 'Tenis' },
  { value: 'volleyball', labelEn: 'Volleyball', labelPl: 'Siatka' },
  { value: 'handball', labelEn: 'Handball', labelPl: 'Ręczna' },
  { value: 'baseball', labelEn: 'Baseball', labelPl: 'Baseball' },
]

type PickPreset =
  | '' | '1' | 'X' | '2' | '1X' | 'X2' | '12'
  | 'BTTS YES' | 'BTTS NO' | 'OVER' | 'UNDER'

const PICK_PRESETS: { value: Exclude<PickPreset, ''>; labelEn: string; labelPl: string }[] = [
  { value: '1', labelEn: '1 (Home)', labelPl: '1 (Gosp.)' },
  { value: 'X', labelEn: 'X (Draw)', labelPl: 'X (Remis)' },
  { value: '2', labelEn: '2 (Away)', labelPl: '2 (Gość)' },
  { value: '1X', labelEn: '1X', labelPl: '1X' },
  { value: 'X2', labelEn: 'X2', labelPl: 'X2' },
  { value: '12', labelEn: '12', labelPl: '12' },
  { value: 'OVER', labelEn: 'Over', labelPl: 'Powyżej' },
  { value: 'UNDER', labelEn: 'Under', labelPl: 'Poniżej' },
  { value: 'BTTS YES', labelEn: 'BTTS Yes', labelPl: 'BTTS Tak' },
  { value: 'BTTS NO', labelEn: 'BTTS No', labelPl: 'BTTS Nie' },
]

export default function MyBetsPage() {
  const { user } = useAuthStore()
  const { fmtOdds } = useOddsFormat()
  const { isPl, t } = useLang()
  const { data, isLoading, isError, error } = useBets({ limit: 200 })
  const { data: betStats } = useBetStats()
  const createBet = useCreateBet()
  const deleteBetMut = useDeleteBet()
  const settleBetMut = useSettleBet()
  const autoSettleMut = useAutoSettleBets()
  const [authOpen, setAuthOpen] = useState(false)
  const [statusFilter, setStatusFilter] = useState<'all' | 'pending' | 'won' | 'lost' | 'void'>('all')

  // Inline score-settlement form state per bet ID
  const [scoreOpenId, setScoreOpenId] = useState<number | null>(null)
  const [homeScoreInput, setHomeScoreInput] = useState('')
  const [awayScoreInput, setAwayScoreInput] = useState('')
  const [settlingId, setSettlingId] = useState<number | null>(null)

  // Add bet form state (declared before effects so dialogOpen guards auto-settle)
  const [homeTeam, setHomeTeam] = useState('')
  const [awayTeam, setAwayTeam] = useState('')
  const [sport, setSport] = useState('football')
  const [pickPreset, setPickPreset] = useState<PickPreset>('1')
  const [lineValue, setLineValue] = useState('2.5')
  const [odds, setOdds] = useState('1.85')
  const [stake, setStake] = useState('10')
  const [matchDate, setMatchDate] = useState(new Date().toISOString().slice(0, 10))
  const [dialogOpen, setDialogOpen] = useState(false)

  const bets = useMemo(() => data?.bets ?? [], [data?.bets])
  const autoSettledOnce = useRef(false)
  useEffect(() => {
    if (!user || autoSettledOnce.current || autoSettleMut.isPending || dialogOpen || createBet.isPending) return
    if (bets.some((b) => b.status === 'pending')) {
      autoSettledOnce.current = true
      autoSettleMut.mutate(undefined, {
        onSuccess: (res) => {
          if (res.settled > 0) {
            toast.success(
              t(
                `Automatycznie rozliczono ${res.settled} typ(y) na podstawie wyników`,
                `Auto-settled ${res.settled} pick${res.settled === 1 ? '' : 's'} from final scores`,
              ),
            )
          }
        },
      })
    }
  }, [user, bets, autoSettleMut, dialogOpen, createBet.isPending, t])
  const filteredBets = statusFilter === 'all'
    ? bets
    : bets.filter((b) => b.status === statusFilter)

  const BET_STATUS_LABELS: Record<string, string> = isPl
    ? { won: 'Wygrany', lost: 'Przegrany', pending: 'W trakcie', void: 'Zwrot' }
    : { won: 'Won', lost: 'Lost', pending: 'Pending', void: 'Void' }

  const isTotalPick = pickPreset === 'OVER' || pickPreset === 'UNDER'
  const composedSelection = isTotalPick
    ? (lineValue.trim()
      ? `${pickPreset} ${lineValue.trim()}${sport === 'tennis' || sport === 'volleyball' ? ' SETS' : ''}`
      : '')
    : pickPreset

  const addBet = () => {
    if (!homeTeam.trim() || !awayTeam.trim() || !composedSelection || createBet.isPending) return
    const h = homeTeam.trim()
    const a = awayTeam.trim()
    createBet.mutate(
      {
        home_team: h,
        away_team: a,
        match_date: matchDate,
        sport,
        bet_selection: composedSelection,
        odds_at_bet: parseFloat(odds) || 1.85,
        stake: parseFloat(stake) || 10,
      },
      {
        onSuccess: () => {
          toast.success(
            t(`Zapisano typ: ${h} vs ${a} (${composedSelection})`, `Saved pick: ${h} vs ${a} (${composedSelection})`),
          )
          setHomeTeam('')
          setAwayTeam('')
          setPickPreset('1')
          setOdds('1.85')
          setStake('10')
          setDialogOpen(false)
        },
        onError: (err) => {
          toast.error((err as Error)?.message ?? t('Nie udało się zapisać typu', 'Could not save pick'))
        },
      },
    )
  }

  const handleQuickSettle = (bet: ApiBet, status: 'won' | 'lost' | 'void') => {
    setSettlingId(bet.id)
    settleBetMut.mutate(
      { betId: bet.id, status },
      {
        onSuccess: (res) => {
          const p = typeof res.profit === 'number'
            ? ` (${res.profit >= 0 ? '+' : ''}${res.profit.toFixed(2)})`
            : ''
          toast.success(`${bet.home_team} vs ${bet.away_team} marked ${status.toUpperCase()}${p}`)
          if (scoreOpenId === bet.id) setScoreOpenId(null)
        },
        onError: (err) => {
          toast.error((err as Error)?.message ?? 'Failed to settle pick')
        },
        onSettled: () => setSettlingId(null),
      },
    )
  }

  const handleScoreSettle = (bet: ApiBet) => {
    const hs = Number.parseInt(homeScoreInput, 10)
    const as_ = Number.parseInt(awayScoreInput, 10)
    if (Number.isNaN(hs) || Number.isNaN(as_) || hs < 0 || as_ < 0) {
      toast.error('Enter valid non-negative home and away scores')
      return
    }
    setSettlingId(bet.id)
    settleBetMut.mutate(
      { betId: bet.id, home_score: hs, away_score: as_ },
      {
        onSuccess: (res) => {
          const st = (res.status || 'settled').toUpperCase()
          const p = typeof res.profit === 'number'
            ? ` (${res.profit >= 0 ? '+' : ''}${res.profit.toFixed(2)})`
            : ''
          toast.success(`Settled ${hs}-${as_} → ${st}${p}`)
          setScoreOpenId(null)
          setHomeScoreInput('')
          setAwayScoreInput('')
        },
        onError: (err) => {
          toast.error((err as Error)?.message ?? 'Failed to settle pick by score')
        },
        onSettled: () => setSettlingId(null),
      },
    )
  }

  const handleAutoSettle = () => {
    autoSettleMut.mutate(undefined, {
      onSuccess: (res) => {
        if (res.settled > 0) {
          toast.success(`Auto-settled ${res.settled} pick${res.settled === 1 ? '' : 's'} from final scores`)
        } else if (res.checked === 0) {
          toast.info('No pending picks to check')
        } else {
          toast.info(`Checked ${res.checked} pending pick${res.checked === 1 ? '' : 's'}, no matching final scores yet`)
        }
      },
      onError: (err) => {
        toast.error((err as Error)?.message ?? 'Auto-settlement failed')
      },
    })
  }

  const removeBet = (id: number) => {
    deleteBetMut.mutate(id, {
      onSuccess: () => toast.success('Pick deleted'),
    })
  }

  // Stats — support both canonical keys (won/lost/pending) and legacy backend keys (won_bets/lost_bets/pending_bets)
  const total = betStats?.total_bets ?? bets.length
  const won = betStats?.won ?? betStats?.won_bets ?? bets.filter((b) => b.status === 'won').length
  const lost = betStats?.lost ?? betStats?.lost_bets ?? bets.filter((b) => b.status === 'lost').length
  const pending = betStats?.pending ?? betStats?.pending_bets ?? bets.filter((b) => b.status === 'pending').length
  const profit = betStats?.total_profit ?? 0
  const winRate = betStats?.win_rate ?? 0
  const roi = betStats?.roi ?? 0

  // Auth gate — prompt sign in for write actions
  if (!user) {
    return (
      <div className="mx-auto max-w-6xl space-y-5 px-3 py-6 sm:px-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">{t('Moje Typy', 'My Picks')}</h1>
          <p className="text-muted-foreground mt-1">
            {t(
              'Zapisuj swoje typy, rozliczaj zakończone mecze automatycznie i śledź skuteczność oraz ROI.',
              'Save your picks, settle finished games automatically, and track hit rate & ROI.',
            )}
          </p>
        </div>
        <Card className="border-dashed">
          <CardContent className="flex flex-col items-center justify-center py-16 gap-4">
            <div className="rounded-full bg-primary/10 p-4">
              <LogIn className="h-8 w-8 text-primary" />
            </div>
            <div className="text-center space-y-1">
              <p className="font-semibold text-lg">{t('Zaloguj się, aby zapisywać typy', 'Sign in to save picks')}</p>
              <p className="text-sm text-muted-foreground max-w-sm">
                {t(
                  'Załóż konto lub zaloguj się, aby prowadzić swój dziennik typów i automatycznie rozliczać kupony.',
                  'Create an account to save picks, auto-settle finished coupons, and track your ROI.',
                )}
              </p>
            </div>
            <Button onClick={() => setAuthOpen(true)} className="gap-2">
              <LogIn className="h-4 w-4" /> {t('Zaloguj się', 'Sign in')}
            </Button>
          </CardContent>
        </Card>
        <AuthDialog open={authOpen} onOpenChange={setAuthOpen} />
      </div>
    )
  }

  return (
    <div className="mx-auto max-w-6xl space-y-5 px-3 py-6 sm:px-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">{t('Moje Typy', 'My Picks')}</h1>
          <p className="text-muted-foreground mt-1 text-sm">
            {t(
              'Śledź swoje kupony. Rozliczaj ręcznie 1 kliknięciem lub automatycznie z oficjalnych wyników.',
              'Track your coupons. Settle manually with 1 click or auto-settle from official scores.',
            )}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="outline"
            onClick={handleAutoSettle}
            disabled={autoSettleMut.isPending || pending === 0}
            className="gap-2"
            title={t('Sprawdź zakończone mecze i rozlicz oczekujące typy', 'Check finished results and settle matching pending picks automatically')}
          >
            {autoSettleMut.isPending
              ? <Loader2 className="h-4 w-4 animate-spin" />
              : <RefreshCw className="h-4 w-4" />}
            {t('Rozlicz auto', 'Auto-settle')}{pending > 0 ? ` (${pending})` : ''}
          </Button>

          <Dialog open={dialogOpen} onOpenChange={setDialogOpen}>
            <DialogTrigger asChild>
              <Button>
                <Plus className="h-4 w-4 mr-2" /> {t('Dodaj typ', 'Add pick')}
              </Button>
            </DialogTrigger>
            <DialogContent>
              <DialogHeader>
                <DialogTitle>{t('Nowy typ', 'New pick')}</DialogTitle>
              </DialogHeader>
              <form
                onSubmit={(e) => {
                  e.preventDefault()
                  addBet()
                }}
                className="grid gap-4 py-1"
              >
                <div className="grid grid-cols-2 gap-3">
                  <div className="space-y-1.5">
                    <Label>{t('Gospodarz', 'Home')}</Label>
                    <Input
                      placeholder={t('np. Arsenal', 'e.g. Arsenal')}
                      value={homeTeam}
                      onChange={(e) => setHomeTeam(e.target.value)}
                      autoFocus
                    />
                  </div>
                  <div className="space-y-1.5">
                    <Label>{t('Gość', 'Away')}</Label>
                    <Input
                      placeholder={t('np. Chelsea', 'e.g. Chelsea')}
                      value={awayTeam}
                      onChange={(e) => setAwayTeam(e.target.value)}
                    />
                  </div>
                </div>

                {/* Tactile sport pills — zero nested Radix portals, zero modal freeze */}
                <div className="space-y-1.5">
                  <Label>{t('Dyscyplina', 'Sport')}</Label>
                  <div className="flex flex-wrap gap-1.5">
                    {SPORTS.map((s) => (
                      <button
                        key={s.value}
                        type="button"
                        onClick={() => setSport(s.value)}
                        className={cn(
                          'rounded-md border px-2.5 py-1 text-xs font-medium transition-colors',
                          sport === s.value
                            ? 'border-primary bg-primary text-primary-foreground font-semibold'
                            : 'border-border bg-panel text-muted-foreground hover:bg-panel-hover hover:text-foreground',
                        )}
                      >
                        {isPl ? s.labelPl : s.labelEn}
                      </button>
                    ))}
                  </div>
                </div>

                {/* Tactile 1-click outcome chips */}
                <div className="space-y-1.5">
                  <Label>{t('Typ / Rynek', 'Market / Pick')}</Label>
                  <div className="grid grid-cols-3 gap-1.5 sm:grid-cols-5">
                    {PICK_PRESETS.map((p) => (
                      <button
                        key={p.value}
                        type="button"
                        onClick={() => setPickPreset(p.value)}
                        className={cn(
                          'rounded-md border px-2 py-1.5 text-xs font-medium transition-colors',
                          pickPreset === p.value
                            ? 'border-ev-solid bg-ev-tint text-on-ev-tint font-bold'
                            : 'border-border bg-panel text-foreground/85 hover:bg-panel-hover',
                        )}
                      >
                        {isPl ? p.labelPl : p.labelEn}
                      </button>
                    ))}
                  </div>
                </div>

                <div className={cn('grid gap-3', isTotalPick ? 'grid-cols-2 sm:grid-cols-4' : 'grid-cols-3')}>
                  <div className="space-y-1.5">
                    <Label>{t('Data', 'Date')}</Label>
                    <Input
                      type="date"
                      value={matchDate}
                      onChange={(e) => setMatchDate(e.target.value)}
                    />
                  </div>
                  {isTotalPick && (
                    <div className="space-y-1.5">
                      <Label>{t('Linia', 'Line')}</Label>
                      <Input
                        type="number"
                        step="0.5"
                        placeholder="2.5"
                        value={lineValue}
                        onChange={(e) => setLineValue(e.target.value)}
                      />
                    </div>
                  )}
                  <div className="space-y-1.5">
                    <Label>{t('Kurs', 'Odds')}</Label>
                    <Input
                      type="number"
                      step="0.01"
                      placeholder="1.85"
                      value={odds}
                      onChange={(e) => setOdds(e.target.value)}
                    />
                  </div>
                  <div className="space-y-1.5">
                    <Label>{t('Stawka', 'Stake')}</Label>
                    <Input
                      type="number"
                      step="0.01"
                      placeholder="10"
                      value={stake}
                      onChange={(e) => setStake(e.target.value)}
                    />
                  </div>
                </div>

                <Button
                  type="submit"
                  className="w-full"
                  disabled={!homeTeam.trim() || !awayTeam.trim() || !composedSelection || createBet.isPending}
                >
                  {createBet.isPending ? <Loader2 className="h-4 w-4 animate-spin mr-2" /> : null}
                  {createBet.isPending ? t('Zapisywanie…', 'Saving…') : t('Zapisz typ', 'Save pick')}
                </Button>
                {createBet.isError && (
                  <p className="text-xs text-destructive text-center">
                    {(createBet.error as Error)?.message ?? t('Nie udało się zapisać typu', 'Couldn’t save the pick')}
                  </p>
                )}
              </form>
            </DialogContent>
          </Dialog>
        </div>
      </div>

      {/* Summary cards */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
        <Card>
          <CardHeader className="pb-1.5"><CardTitle className="text-xs text-muted-foreground">{t('Wszystkie', 'Total')}</CardTitle></CardHeader>
          <CardContent><span className="text-2xl font-bold tabular-nums">{total}</span></CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-1.5"><CardTitle className="text-xs text-muted-foreground">{t('Wygrane', 'Won')}</CardTitle></CardHeader>
          <CardContent><span className="text-2xl font-bold text-emerald-500 tabular-nums">{won}</span></CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-1.5"><CardTitle className="text-xs text-muted-foreground">{t('Przegrane', 'Lost')}</CardTitle></CardHeader>
          <CardContent><span className="text-2xl font-bold text-red-500 tabular-nums">{lost}</span></CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-1.5"><CardTitle className="text-xs text-muted-foreground">{t('W trakcie', 'Pending')}</CardTitle></CardHeader>
          <CardContent><span className="text-2xl font-bold text-muted-foreground tabular-nums">{pending}</span></CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-1.5"><CardTitle className="text-xs text-muted-foreground">{t('Skuteczność', 'Hit rate')}</CardTitle></CardHeader>
          <CardContent className="space-y-1">
            <span className={cn('text-2xl font-bold tabular-nums', Number(winRate ?? 0) >= 50 ? 'text-emerald-500' : 'text-red-500')}>
              {typeof winRate === 'number' && Number.isFinite(winRate) && winRate > 0 ? `${winRate.toFixed(0)}%` : '-'}
            </span>
            <Progress value={typeof winRate === 'number' && Number.isFinite(winRate) ? winRate : 0} className="h-1.5" />
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-1.5"><CardTitle className="text-xs text-muted-foreground">{t('Zysk / strata', 'Profit / loss')}</CardTitle></CardHeader>
          <CardContent>
            <span className={cn('text-2xl font-bold tabular-nums', Number(profit ?? 0) >= 0 ? 'text-emerald-500' : 'text-red-500')}>
              {typeof profit === 'number' && Number.isFinite(profit) ? `${profit >= 0 ? '+' : ''}${profit.toFixed(2)}` : '-'}
            </span>
            {typeof roi === 'number' && Number.isFinite(roi) && roi !== 0 && (
              <p className="text-[10px] text-muted-foreground mt-0.5">ROI: {roi > 0 ? '+' : ''}{roi.toFixed(1)}%</p>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Filter pills + auto-settlement note */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-1.5">
          {(['all', 'pending', 'won', 'lost', 'void'] as const).map((st) => {
            const count = st === 'all' ? bets.length : bets.filter((b) => b.status === st).length
            return (
              <Button
                key={st}
                size="sm"
                variant={statusFilter === st ? 'default' : 'outline'}
                className="h-7 px-2.5 text-xs capitalize"
                onClick={() => setStatusFilter(st)}
              >
                {st} ({count})
              </Button>
            )
          })}
        </div>
        <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
          <CheckCircle2 className="h-3.5 w-3.5 text-emerald-500 shrink-0" />
          Auto-settlement also runs 3× daily via GitHub Actions after final scores arrive.
        </p>
      </div>

      {/* Error state */}
      {isError && (
        <div className="flex items-center gap-3 rounded-xl border border-destructive/50 bg-destructive/10 p-4">
          <AlertCircle className="h-5 w-5 text-destructive shrink-0" />
          <div>
            <p className="text-sm font-medium text-destructive">Couldn’t load your picks</p>
            <p className="text-xs text-muted-foreground">{(error as Error)?.message ?? 'The server is not responding'}</p>
          </div>
        </div>
      )}

      {/* Loading */}
      {isLoading && (
        <div className="flex items-center justify-center py-16">
          <Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />
        </div>
      )}

      {/* Bet list */}
      {!isLoading && (
        <div className="space-y-3">
          {filteredBets.length === 0 && !isError && (
            <Card className="border-dashed">
              <CardContent className="py-16 text-center space-y-3">
                <div className="rounded-full bg-muted p-3 w-fit mx-auto">
                  <Target className="h-6 w-6 text-muted-foreground" />
                </div>
                <p className="text-muted-foreground">
                  {bets.length === 0
                    ? 'No picks saved yet. Click "Add pick" or save directly from Lines & Totals.'
                    : `No ${statusFilter} picks.`}
                </p>
              </CardContent>
            </Card>
          )}
          {filteredBets.map((bet: ApiBet) => {
            const isPending = bet.status === 'pending'
            const isBusy = settlingId === bet.id && settleBetMut.isPending
            const hasScore = bet.home_score != null && bet.away_score != null
            const realizedProfit =
              typeof bet.profit === 'number'
                ? bet.profit
                : bet.status === 'won' && bet.stake != null && bet.odds_at_bet != null
                  ? bet.stake * (bet.odds_at_bet - 1)
                  : bet.status === 'lost' && bet.stake != null
                    ? -bet.stake
                    : bet.status === 'void'
                      ? 0
                      : null

            return (
              <Card key={bet.id} className="p-4 hover:bg-muted/20 transition-colors">
                <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:gap-4">
                  <div className="flex items-center gap-3 flex-1 min-w-0">
                    {/* Result icon */}
                    <div className={cn(
                      'shrink-0 rounded-full p-2',
                      bet.status === 'won' && 'bg-emerald-500/10',
                      bet.status === 'lost' && 'bg-red-500/10',
                      bet.status === 'pending' && 'bg-muted',
                      bet.status === 'void' && 'bg-yellow-500/10',
                    )}>
                      {bet.status === 'won' && <TrendingUp className="h-4 w-4 text-emerald-500" />}
                      {bet.status === 'lost' && <TrendingDown className="h-4 w-4 text-red-500" />}
                      {bet.status === 'pending' && <Minus className="h-4 w-4 text-muted-foreground" />}
                      {bet.status === 'void' && <Minus className="h-4 w-4 text-yellow-500" />}
                    </div>

                    {/* Details */}
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2 flex-wrap">
                        <EntityAvatar name={bet.home_team} sport={bet.sport} media={bet.homeMedia} size="xs" />
                        <p className="font-medium text-sm truncate">
                          {bet.home_team} vs {bet.away_team}
                        </p>
                        <EntityAvatar name={bet.away_team} sport={bet.sport} media={bet.awayMedia} size="xs" />
                        {hasScore && (
                          <Badge variant="secondary" className="text-[10px] py-0 h-5 font-mono">
                            FT {bet.home_score}-{bet.away_score}
                          </Badge>
                        )}
                      </div>
                      <div className="flex items-center gap-2 mt-1 flex-wrap">
                        <Badge variant="outline" className="text-[10px] py-0 h-5 font-mono">
                          {bet.bet_selection}
                        </Badge>
                        {bet.sport && (
                          <span className="text-[10px] uppercase tracking-wide text-muted-foreground/80">
                            {bet.sport}
                          </span>
                        )}
                        {bet.odds_at_bet != null && (
                          <span className="text-[10px] text-muted-foreground">
                            @ <span className="font-mono">{fmtOdds(Number(bet.odds_at_bet))}</span>
                          </span>
                        )}
                        {bet.stake != null && (
                          <span className="text-[10px] text-muted-foreground">
                            Stake: <span className="font-mono">{bet.stake}</span>
                          </span>
                        )}
                        {bet.match_date && (
                          <span className="text-[10px] text-muted-foreground/60">{bet.match_date}</span>
                        )}
                      </div>
                    </div>
                  </div>

                  {/* Right controls: quick settle (when pending) OR settled profit + status + delete */}
                  <div className="flex items-center justify-end gap-1.5 flex-wrap shrink-0">
                    {isPending ? (
                      <>
                        <Button
                          size="sm"
                          variant="outline"
                          disabled={isBusy}
                          onClick={() => handleQuickSettle(bet, 'won')}
                          className="h-7 px-2 text-xs text-emerald-600 border-emerald-500/30 hover:bg-emerald-500/10 hover:text-emerald-700"
                          title="Mark pick as Won"
                        >
                          <Check className="h-3.5 w-3.5 mr-1" /> Won
                        </Button>
                        <Button
                          size="sm"
                          variant="outline"
                          disabled={isBusy}
                          onClick={() => handleQuickSettle(bet, 'lost')}
                          className="h-7 px-2 text-xs text-red-600 border-red-500/30 hover:bg-red-500/10 hover:text-red-700"
                          title="Mark pick as Lost"
                        >
                          <X className="h-3.5 w-3.5 mr-1" /> Lost
                        </Button>
                        <Button
                          size="sm"
                          variant="outline"
                          disabled={isBusy}
                          onClick={() => handleQuickSettle(bet, 'void')}
                          className="h-7 px-2 text-xs text-amber-600 border-amber-500/30 hover:bg-amber-500/10 hover:text-amber-700"
                          title="Mark pick as Void / Push"
                        >
                          <Ban className="h-3 w-3 mr-1" /> Void
                        </Button>
                        <Button
                          size="sm"
                          variant={scoreOpenId === bet.id ? 'secondary' : 'ghost'}
                          disabled={isBusy}
                          onClick={() => {
                            if (scoreOpenId === bet.id) {
                              setScoreOpenId(null)
                            } else {
                              setScoreOpenId(bet.id)
                              setHomeScoreInput('')
                              setAwayScoreInput('')
                            }
                          }}
                          className="h-7 px-2 text-xs"
                          title="Enter exact final score to evaluate pick automatically"
                        >
                          <Calculator className="h-3.5 w-3.5 mr-1" /> Score
                        </Button>
                      </>
                    ) : (
                      <>
                        {realizedProfit !== null && typeof realizedProfit === 'number' && Number.isFinite(realizedProfit) && (
                          <span className={cn(
                            'text-xs font-mono font-semibold tabular-nums mr-1',
                            realizedProfit > 0 && 'text-emerald-600',
                            realizedProfit < 0 && 'text-red-600',
                            realizedProfit === 0 && 'text-muted-foreground',
                          )}>
                            {realizedProfit > 0 ? '+' : ''}{realizedProfit.toFixed(2)}
                          </span>
                        )}
                        <Badge className={cn(
                          'shrink-0',
                          bet.status === 'won' && 'bg-emerald-500/10 text-emerald-600 border-emerald-500/30',
                          bet.status === 'lost' && 'bg-red-500/10 text-red-600 border-red-500/30',
                          bet.status === 'void' && 'bg-yellow-500/10 text-yellow-600 border-yellow-500/30',
                        )} variant="outline">
                          {BET_STATUS_LABELS[bet.status] ?? bet.status}
                        </Badge>
                      </>
                    )}

                    {/* Delete */}
                    <Button
                      variant="ghost"
                      size="icon"
                      className="h-8 w-8 shrink-0"
                      onClick={() => removeBet(bet.id)}
                      disabled={deleteBetMut.isPending}
                      title="Delete pick"
                    >
                      <Trash2 className="h-3.5 w-3.5 text-muted-foreground" />
                    </Button>
                  </div>
                </div>

                {/* Inline exact-score evaluation bar */}
                {isPending && scoreOpenId === bet.id && (
                  <div className="mt-3 pt-3 border-t flex flex-wrap items-center gap-2 text-xs">
                    <span className="text-muted-foreground">Final score:</span>
                    <Input
                      type="number"
                      min={0}
                      placeholder={bet.home_team.slice(0, 12)}
                      value={homeScoreInput}
                      onChange={(e) => setHomeScoreInput(e.target.value)}
                      className="h-7 w-24 text-xs"
                    />
                    <span className="font-bold text-muted-foreground">-</span>
                    <Input
                      type="number"
                      min={0}
                      placeholder={bet.away_team.slice(0, 12)}
                      value={awayScoreInput}
                      onChange={(e) => setAwayScoreInput(e.target.value)}
                      className="h-7 w-24 text-xs"
                    />
                    <Button
                      size="sm"
                      className="h-7 px-3 text-xs"
                      disabled={isBusy || homeScoreInput === '' || awayScoreInput === ''}
                      onClick={() => handleScoreSettle(bet)}
                    >
                      {isBusy ? <Loader2 className="h-3 w-3 animate-spin mr-1" /> : null}
                      Settle by score
                    </Button>
                    <span className="text-[11px] text-muted-foreground">
                      Evaluates {bet.bet_selection} automatically (handles O/U pushes &amp; BTTS).
                    </span>
                  </div>
                )}
              </Card>
            )
          })}
        </div>
      )}
    </div>
  )
}
