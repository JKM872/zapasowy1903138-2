// ============================================================================
// Pickly Analysis Newsroom – Daily AI-assisted match previews & Decision Manager
// ============================================================================
'use client'

import { Suspense, useEffect, useMemo, useState } from 'react'
import Link from 'next/link'
import { useRouter, useSearchParams } from 'next/navigation'
import { useQuery } from '@tanstack/react-query'
import {
  ArrowLeft, BookmarkPlus, Check, Clock, Crown, Loader2, Lock, Newspaper,
  Search, Share2, ShieldAlert, ShieldCheck, Sparkles, TrendingDown, Users,
} from 'lucide-react'
import { toast } from 'sonner'
import { Card, CardContent } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { cn } from '@/lib/utils'
import {
  articleCoverSrc, getArticles, teamHref,
  type ArticleDecisionManager, type EditorialArticle,
} from '@/lib/api'
import { EntityAvatar } from '@/components/match/SideAvatar'
import { SportIcon } from '@/components/shared/SportIcon'
import { useAuthStore } from '@/store/authStore'
import { useOddsFormat } from '@/store/oddsFormatStore'
import { useCreateBet } from '@/hooks/useMatches'
import { AuthDialog } from '@/components/auth/AuthDialog'
import { RiskDisclaimer } from '@/components/top/RiskDisclaimer'

const SPORT_FILTERS = [
  { id: 'all', label: 'All sports' },
  { id: 'football', label: 'Football' },
  { id: 'basketball', label: 'Basketball' },
  { id: 'hockey', label: 'Hockey' },
  { id: 'tennis', label: 'Tennis' },
  { id: 'volleyball', label: 'Volleyball' },
  { id: 'handball', label: 'Handball' },
]

function actionBadgeProps(action?: string): { label: string; cls: string } {
  switch ((action || '').toUpperCase()) {
    case 'PUBLISH_STRONG':
      return { label: 'High Conviction', cls: 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border-emerald-500/30' }
    case 'PUBLISH_STANDARD':
      return { label: 'Approved Value', cls: 'bg-sky-500/15 text-sky-600 dark:text-sky-400 border-sky-500/30' }
    case 'SKIP_TRAP':
      return { label: 'Trap Caution', cls: 'bg-red-500/15 text-red-600 dark:text-red-400 border-red-500/30' }
    default:
      return { label: 'Watchlist', cls: 'bg-amber-500/15 text-amber-600 dark:text-amber-400 border-amber-500/30' }
  }
}

function DecisionBadge({ dm }: { dm?: ArticleDecisionManager | null }) {
  if (!dm) return null
  const pct = Math.round((dm.approveProb ?? 0.5) * 100)
  const meta = actionBadgeProps(dm.action)
  return (
    <Badge variant="outline" className={cn('text-[11px] font-medium gap-1', meta.cls)}>
      <ShieldCheck className="h-3 w-3" />
      {meta.label} · {pct}%
    </Badge>
  )
}

function ArticleCover({ article, tall }: { article: EditorialArticle; tall?: boolean }) {
  const [failed, setFailed] = useState(false)
  const src = articleCoverSrc(article.coverUrl)

  if (src && !failed) {
    return (
      <div className={cn('relative w-full overflow-hidden bg-zinc-950', tall ? 'aspect-[16/9] max-h-[420px]' : 'aspect-[16/9]')}>
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img
          src={src}
          alt={article.headline}
          className="h-full w-full object-cover transition-transform duration-500 group-hover:scale-[1.02]"
          onError={() => setFailed(true)}
          loading="lazy"
        />
        <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-black/65 via-black/15 to-transparent" />
        <div className="absolute bottom-3 left-3 right-3 flex items-center justify-between gap-2">
          <Badge className="bg-black/70 text-white border-white/15 backdrop-blur-xs text-[11px]">
            {article.league}
          </Badge>
          {article.tacticalAngle && (
            <Badge variant="secondary" className="hidden sm:inline-flex bg-black/65 text-emerald-300 border-emerald-400/20 text-[11px]">
              {article.tacticalAngle}
            </Badge>
          )}
        </div>
      </div>
    )
  }

  return (
    <div className={cn(
      'relative flex flex-col items-center justify-center gap-3 w-full bg-gradient-to-br from-emerald-950 via-slate-900 to-zinc-950 p-6 text-white',
      tall ? 'aspect-[16/9] max-h-[380px]' : 'aspect-[16/9]',
    )}>
      <div className="flex items-center gap-4">
        <EntityAvatar name={article.home} sport={article.sport} media={article.homeMedia} size={tall ? 'lg' : 'md'} />
        <span className="text-xs font-bold uppercase tracking-widest text-emerald-400">VS</span>
        <EntityAvatar name={article.away} sport={article.sport} media={article.awayMedia} size={tall ? 'lg' : 'md'} />
      </div>
      <div className="text-center">
        <p className="text-xs uppercase tracking-wider text-emerald-300/90">{article.league}</p>
        <p className="text-sm font-semibold mt-0.5">{article.home} vs {article.away}</p>
      </div>
    </div>
  )
}

function ArticleReader({
  article,
  onBack,
}: {
  article: EditorialArticle
  onBack: () => void
}) {
  const user = useAuthStore((s) => s.user)
  const { fmtOdds } = useOddsFormat()
  const createBet = useCreateBet()
  const [authOpen, setAuthOpen] = useState(false)
  const [copied, setCopied] = useState(false)

  const handleShare = async () => {
    const url = typeof window !== 'undefined'
      ? `${window.location.origin}/analysis?article=${encodeURIComponent(article.slug)}`
      : ''
    try {
      await navigator.clipboard.writeText(url)
      setCopied(true)
      toast.success('Article link copied to clipboard')
      setTimeout(() => setCopied(false), 2000)
    } catch {
      toast.error('Could not copy link')
    }
  }

  const handleSaveModelPick = () => {
    const mp = article.modelPick
    if (!mp || mp.locked || !mp.pickLabel) return
    if (!user) {
      setAuthOpen(true)
      return
    }
    const sel = mp.pickLabel.toUpperCase()
    createBet.mutate(
      {
        home_team: article.home,
        away_team: article.away,
        match_date: article.date,
        sport: article.sport,
        league: article.league,
        bet_selection: sel,
        odds_at_bet: mp.odds ?? 1.85,
        stake: 10,
      },
      {
        onSuccess: () => toast.success(`Saved ${article.home} vs ${article.away} (${sel}) to My Picks`),
        onError: (err) => toast.error((err as Error)?.message ?? 'Could not save pick'),
      },
    )
  }

  const dm = article.decisionManager
  const mp = article.modelPick

  return (
    <article className="mx-auto max-w-4xl space-y-6">
      {/* Top action bar */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Button variant="ghost" size="sm" onClick={onBack} className="gap-1.5 -ml-2">
          <ArrowLeft className="h-4 w-4" /> All analysis
        </Button>
        <div className="flex items-center gap-2">
          <Button variant="outline" size="sm" onClick={handleShare} className="gap-1.5">
            {copied ? <Check className="h-3.5 w-3.5 text-emerald-500" /> : <Share2 className="h-3.5 w-3.5" />}
            {copied ? 'Copied' : 'Share article'}
          </Button>
          <Link href="/totals">
            <Button variant="outline" size="sm">Lines &amp; Totals</Button>
          </Link>
        </div>
      </div>

      {/* Headline & metadata */}
      <header className="space-y-4">
        <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
          <Badge variant="secondary" className="gap-1 capitalize">
            <SportIcon sport={article.sport} className="h-3.5 w-3.5" />
            {article.sport.replace('_', ' ')}
          </Badge>
          <span>{article.league}</span>
          <span>·</span>
          <span>{article.date}{article.time ? ` ${article.time} UTC` : ''}</span>
          {article.readingTimeMin && (
            <>
              <span>·</span>
              <span className="inline-flex items-center gap-1">
                <Clock className="h-3 w-3" /> {article.readingTimeMin} min read
              </span>
            </>
          )}
          <DecisionBadge dm={dm} />
        </div>

        <h1 className="text-2xl sm:text-4xl font-bold tracking-tight leading-tight">
          {article.headline}
        </h1>
        <p className="text-base sm:text-lg text-muted-foreground leading-relaxed">
          {article.deck}
        </p>

        {/* Matchup bar with team history links */}
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border bg-card px-4 py-3">
          <div className="flex flex-wrap items-center gap-3">
            <Link
              href={teamHref(article.home, article.sport)}
              className="inline-flex items-center gap-2 font-semibold text-sm hover:text-primary hover:underline"
            >
              <EntityAvatar name={article.home} sport={article.sport} media={article.homeMedia} size="sm" />
              {article.home}
            </Link>
            <span className="text-xs font-bold uppercase text-muted-foreground">vs</span>
            <Link
              href={teamHref(article.away, article.sport)}
              className="inline-flex items-center gap-2 font-semibold text-sm hover:text-primary hover:underline"
            >
              <EntityAvatar name={article.away} sport={article.sport} media={article.awayMedia} size="sm" />
              {article.away}
            </Link>
          </div>
          {article.droppingOdds?.dropPct != null && (
            <Badge variant="outline" className="gap-1 text-amber-600 border-amber-500/30 bg-amber-500/10 text-xs">
              <TrendingDown className="h-3.5 w-3.5" />
              Odds drop {article.droppingOdds.dropPct}%
            </Badge>
          )}
        </div>
      </header>

      {/* Cover image */}
      <Card className="overflow-hidden border-0 shadow-md">
        <ArticleCover article={article} tall />
      </Card>

      {/* Key Metrics Strip */}
      {article.keyMetrics && article.keyMetrics.length > 0 && (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          {article.keyMetrics.slice(0, 4).map((m) => (
            <Card key={m.label} className="p-3">
              <p className="text-[11px] uppercase tracking-wider text-muted-foreground">{m.label}</p>
              <p className="text-sm font-bold mt-0.5 tabular-nums">{m.value}</p>
            </Card>
          ))}
        </div>
      )}

      {/* Key Takeaways */}
      {article.keyTakeaways && article.keyTakeaways.length > 0 && (
        <Card className="border-primary/25 bg-primary/[0.03]">
          <CardContent className="p-5 space-y-2.5">
            <p className="text-xs font-semibold uppercase tracking-wider text-primary flex items-center gap-1.5">
              <Sparkles className="h-3.5 w-3.5" /> Key takeaways
            </p>
            <ul className="space-y-1.5 text-sm">
              {article.keyTakeaways.map((bullet, idx) => (
                <li key={idx} className="flex items-start gap-2">
                  <span className="mt-1.5 h-1.5 w-1.5 rounded-full bg-primary shrink-0" />
                  <span className="leading-relaxed">{bullet}</span>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      )}

      {/* Article body sections */}
      <div className="space-y-6">
        {(article.sections ?? []).map((sec, i) => (
          <section key={i} className="space-y-2.5">
            <h2 className="text-xl font-bold tracking-tight">{sec.heading}</h2>
            {(sec.paragraphs ?? []).map((para, pi) => (
              <p key={pi} className="text-[15px] leading-7 text-foreground/90">
                {para}
              </p>
            ))}
          </section>
        ))}
      </div>

      {/* Availability / Lineup watch */}
      {article.availability && ((article.availability.home?.length ?? 0) > 0 || (article.availability.away?.length ?? 0) > 0) && (
        <Card>
          <CardContent className="p-5 space-y-3">
            <p className="text-xs font-semibold uppercase tracking-wider text-muted-foreground flex items-center gap-1.5">
              <Users className="h-3.5 w-3.5" /> Availability &amp; lineup watch
            </p>
            <div className="grid gap-4 sm:grid-cols-2 text-sm">
              <div>
                <p className="font-semibold mb-1.5">{article.home}</p>
                {(article.availability.home?.length ?? 0) > 0 ? (
                  <ul className="space-y-1 text-xs text-muted-foreground">
                    {article.availability.home!.map((r, i) => (
                      <li key={i}><strong className="text-foreground">{r.player}</strong> ({r.status})</li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-xs text-muted-foreground">No major absences flagged.</p>
                )}
              </div>
              <div>
                <p className="font-semibold mb-1.5">{article.away}</p>
                {(article.availability.away?.length ?? 0) > 0 ? (
                  <ul className="space-y-1 text-xs text-muted-foreground">
                    {article.availability.away!.map((r, i) => (
                      <li key={i}><strong className="text-foreground">{r.player}</strong> ({r.status})</li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-xs text-muted-foreground">No major absences flagged.</p>
                )}
              </div>
            </div>
          </CardContent>
        </Card>
      )}

      {/* AI Decision Manager + PicklyPro Model Box */}
      <div className="grid gap-4 md:grid-cols-2">
        {dm && (
          <Card className="p-5 space-y-3">
            <div className="flex items-center justify-between gap-2">
              <p className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                AI Decision Manager
              </p>
              <DecisionBadge dm={dm} />
            </div>
            <div className="grid grid-cols-3 gap-2 text-center">
              <div className="rounded-lg bg-muted/50 p-2.5">
                <p className="text-[10px] uppercase text-muted-foreground">Approval</p>
                <p className="text-lg font-bold tabular-nums text-emerald-500">
                  {Math.round((dm.approveProb ?? 0.5) * 100)}%
                </p>
              </div>
              <div className="rounded-lg bg-muted/50 p-2.5">
                <p className="text-[10px] uppercase text-muted-foreground">Trap risk</p>
                <p className={cn(
                  'text-sm font-bold uppercase mt-1',
                  dm.trapRisk === 'low' && 'text-emerald-500',
                  dm.trapRisk === 'medium' && 'text-amber-500',
                  dm.trapRisk === 'high' && 'text-red-500',
                )}>
                  {dm.trapRisk}
                </p>
              </div>
              <div className="rounded-lg bg-muted/50 p-2.5">
                <p className="text-[10px] uppercase text-muted-foreground">Confidence</p>
                <p className="text-lg font-bold tabular-nums">
                  {Math.round((dm.confidence ?? 0.7) * 100)}%
                </p>
              </div>
            </div>
            <p className="text-[11px] text-muted-foreground">
              Calibrated risk screening evaluating form, H2H line coverage, market pricing, and team news.
            </p>
          </Card>
        )}

        {mp && (
          <Card className={cn('p-5 space-y-3', mp.locked && 'border-primary/40 bg-primary/[0.03]')}>
            <div className="flex items-center justify-between gap-2">
              <p className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                PicklyPro Model Box
              </p>
              <Badge variant={mp.grade === 'A' ? 'default' : 'secondary'}>
                Grade {mp.grade}
              </Badge>
            </div>

            {mp.locked ? (
              <div className="space-y-3">
                <div className="flex items-start gap-2.5">
                  <Lock className="h-5 w-5 text-primary shrink-0 mt-0.5" />
                  <div className="text-sm">
                    <p className="font-semibold">Grade A Pro Selection</p>
                    <p className="text-xs text-muted-foreground mt-0.5">
                      Unlock the exact side, model probability, expected value, and H2H cover matrix with PicklyPro Pass.
                    </p>
                  </div>
                </div>
                <Link href="/pricing" className="block">
                  <Button className="w-full gap-1.5">
                    <Crown className="h-4 w-4" /> Unlock Grade A ($6.99/wk or $19.99/mo)
                  </Button>
                </Link>
              </div>
            ) : (
              <div className="space-y-3">
                <div className="flex items-baseline justify-between gap-2">
                  <span className="text-lg font-bold font-mono text-primary">{mp.pickLabel}</span>
                  {mp.odds != null && (
                    <span className="text-sm font-mono font-semibold">@ {fmtOdds(Number(mp.odds))}</span>
                  )}
                </div>
                <div className="flex flex-wrap gap-3 text-xs text-muted-foreground">
                  {mp.edgePct != null && <span>Edge: <strong className="text-emerald-500">+{mp.edgePct}%</strong></span>}
                  {mp.evPct != null && <span>EV: <strong className="text-emerald-500">+{mp.evPct}%</strong></span>}
                  {mp.modelProbPct != null && <span>Model: <strong>{mp.modelProbPct}%</strong></span>}
                </div>
                <Button
                  size="sm"
                  variant="outline"
                  className="w-full gap-1.5"
                  onClick={handleSaveModelPick}
                  disabled={createBet.isPending}
                >
                  <BookmarkPlus className="h-4 w-4" /> Save pick to My Picks
                </Button>
              </div>
            )}
          </Card>
        )}
      </div>

      <RiskDisclaimer compact />
      <AuthDialog open={authOpen} onOpenChange={setAuthOpen} />
    </article>
  )
}

function ArticleSlugReader({ onSlug }: { onSlug: (slug: string | null) => void }) {
  const searchParams = useSearchParams()
  const slug = searchParams.get('article')
  useEffect(() => {
    onSlug(slug)
  }, [slug, onSlug])
  return null
}

function AnalysisContent({ initialArticles = [] }: { initialArticles?: EditorialArticle[] }) {
  const router = useRouter()
  const [activeSlug, setActiveSlug] = useState<string | null>(null)
  const [sport, setSport] = useState('all')
  const [search, setSearch] = useState('')

  const { data, isLoading, isError } = useQuery({
    queryKey: ['articles', sport],
    queryFn: () => getArticles({ sport, limit: 36 }),
    staleTime: 120_000,
  })

  const baseList = useMemo(() => {
    if (data?.articles && data.articles.length > 0) return data.articles
    if (sport === 'all') return initialArticles
    return initialArticles.filter((a) => (a.sport || '').toLowerCase() === sport)
  }, [data?.articles, initialArticles, sport])

  const articles = useMemo(() => {
    const q = search.trim().toLowerCase()
    if (!q) return baseList
    return baseList.filter((a) =>
      `${a.headline} ${a.home} ${a.away} ${a.league} ${a.deck}`.toLowerCase().includes(q),
    )
  }, [baseList, search])

  const selectedArticle = useMemo(() => {
    if (!activeSlug) return null
    return baseList.find((a) => a.slug === activeSlug) ?? null
  }, [activeSlug, baseList])

  const closeArticle = () => {
    router.push('/analysis')
  }

  if (selectedArticle) {
    return (
      <div className="mx-auto max-w-6xl px-3 py-6 sm:px-4">
        <ArticleReader article={selectedArticle} onBack={closeArticle} />
      </div>
    )
  }

  const lead = articles[0]
  const rest = articles.slice(1)

  return (
    <div className="mx-auto max-w-6xl space-y-6 px-3 py-6 sm:px-4">
      {/* Header */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <Badge variant="secondary" className="mb-2 gap-1">
            <Newspaper className="h-3.5 w-3.5" /> PicklyPro Newsroom
          </Badge>
          <h1 className="text-2xl sm:text-3xl font-bold tracking-tight">
            Match Analysis &amp; Previews
          </h1>
          <p className="text-sm text-muted-foreground mt-1 max-w-2xl">
            Data-backed pre-match briefings combining H2H line coverage, bookmaker pricing,
            lineup alerts, and our calibrated AI Decision Manager.
          </p>
        </div>
        <div className="relative w-full sm:w-64">
          <Search className="h-4 w-4 text-muted-foreground absolute left-3 top-1/2 -translate-y-1/2" />
          <Input
            placeholder="Search team or league..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="pl-9 h-9"
          />
        </div>
      </div>

      {/* Sport filters */}
      <div className="flex flex-wrap items-center gap-1.5">
        {SPORT_FILTERS.map((s) => (
          <Button
            key={s.id}
            size="sm"
            variant={sport === s.id ? 'default' : 'outline'}
            className="h-8 px-3 text-xs"
            onClick={() => setSport(s.id)}
          >
            {s.label}
          </Button>
        ))}
      </div>

      <Suspense fallback={null}>
        <ArticleSlugReader onSlug={setActiveSlug} />
      </Suspense>

      {isLoading && articles.length === 0 && (
        <div className="flex items-center justify-center py-20">
          <Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />
        </div>
      )}

      {isError && (
        <Card className="p-8 text-center space-y-2 border-destructive/40">
          <ShieldAlert className="h-6 w-6 text-destructive mx-auto" />
          <p className="font-medium text-sm">Could not load editorial briefings right now.</p>
        </Card>
      )}

      {!isLoading && !isError && articles.length === 0 && (
        <Card className="p-12 text-center border-dashed space-y-2">
          <Newspaper className="h-8 w-8 text-muted-foreground mx-auto" />
          <p className="font-semibold">No articles match this filter yet</p>
          <p className="text-xs text-muted-foreground">
            Fresh daily previews publish automatically after the morning and midday data pipelines.
          </p>
        </Card>
      )}

      {/* Featured Lead Story */}
      {lead && (
        <Link href={`/analysis/${lead.slug}`} className="block group">
          <Card className="cursor-pointer overflow-hidden border-primary/25 hover:border-primary/50 transition-all shadow-sm">
          <div className="grid md:grid-cols-12">
            <div className="md:col-span-7">
              <ArticleCover article={lead} />
            </div>
            <div className="md:col-span-5 p-5 sm:p-6 flex flex-col justify-between gap-4">
              <div className="space-y-3">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge className="bg-primary text-primary-foreground text-[11px]">Featured</Badge>
                  <DecisionBadge dm={lead.decisionManager} />
                </div>
                <h2 className="text-xl sm:text-2xl font-bold tracking-tight group-hover:text-primary transition-colors">
                  {lead.headline}
                </h2>
                <p className="text-sm text-muted-foreground line-clamp-3 leading-relaxed">
                  {lead.deck}
                </p>
              </div>
              <div className="flex items-center justify-between pt-3 border-t text-xs text-muted-foreground">
                <div className="flex items-center gap-2 min-w-0">
                  <EntityAvatar name={lead.home} sport={lead.sport} media={lead.homeMedia} size="xs" />
                  <EntityAvatar name={lead.away} sport={lead.sport} media={lead.awayMedia} size="xs" />
                  <span className="truncate">{lead.date}</span>
                </div>
                <span className="font-medium text-primary shrink-0">Read preview →</span>
              </div>
            </div>
          </div>
          </Card>
        </Link>
      )}

      {/* Secondary Article Grid */}
      {rest.length > 0 && (
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {rest.map((art) => (
            <Link key={art.slug} href={`/analysis/${art.slug}`} className="group flex">
              <Card className="cursor-pointer overflow-hidden flex flex-col flex-1 hover:border-primary/40 transition-all">
              <ArticleCover article={art} />
              <div className="p-4 flex flex-col flex-1 justify-between gap-3">
                <div className="space-y-2">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <DecisionBadge dm={art.decisionManager} />
                    {art.modelPick?.grade && (
                      <Badge variant={art.modelPick.grade === 'A' ? 'default' : 'outline'} className="text-[10px]">
                        Grade {art.modelPick.grade}
                      </Badge>
                    )}
                  </div>
                  <h3 className="font-bold text-base leading-snug group-hover:text-primary transition-colors line-clamp-2">
                    {art.headline}
                  </h3>
                  <p className="text-xs text-muted-foreground line-clamp-2 leading-relaxed">
                    {art.deck}
                  </p>
                </div>
                <div className="flex items-center justify-between pt-2.5 border-t text-[11px] text-muted-foreground">
                  <div className="flex items-center gap-1.5 min-w-0">
                    <EntityAvatar name={art.home} sport={art.sport} media={art.homeMedia} size="xs" />
                    <EntityAvatar name={art.away} sport={art.sport} media={art.awayMedia} size="xs" />
                    <span className="truncate">{art.home} vs {art.away}</span>
                  </div>
                  <span className="shrink-0">{art.readingTimeMin ?? 3}m</span>
                </div>
              </div>
              </Card>
            </Link>
          ))}
        </div>
      )}
    </div>
  )
}

export function AnalysisClient({ initialArticles = [] }: { initialArticles?: EditorialArticle[] }) {
  return <AnalysisContent initialArticles={initialArticles} />
}
