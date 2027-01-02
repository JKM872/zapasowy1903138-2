// ============================================================================
// ArticleInteractiveView – Bilingual PL/EN reader + Share & Save Pick controls
// Used on static /analysis/[slug] pages so Googlebot gets full EN SSR while
// human readers get instant PL/EN switching, TL;DR verdict, Share & My Picks.
// ============================================================================
'use client'

import { useState } from 'react'
import Link from 'next/link'
import { useQuery } from '@tanstack/react-query'
import {
  ArrowLeft, Calendar, Check, Clock, Crown, Lock, Newspaper,
  Share2, ShieldCheck, Sparkles, TrendingUp, AlertTriangle,
} from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { getArticleBySlug, type EditorialArticleLocale } from '@/lib/api'
import { useLang } from '@/store/languageStore'
import { useOddsFormat } from '@/store/oddsFormatStore'
import { AddToPicksButton } from '@/components/shared/AddToPicksButton'
import { ArticleProofStrip } from './ArticleProofStrip'
import type { StaticArticle } from '@/lib/staticArticles'

interface Props {
  article: StaticArticle
  sportSlug?: string
  sportName?: string
  coverUrl?: string | null
}

function cleanAngle(league: string, angle?: string): string {
  if (!angle) return ''
  const lg = league.trim()
  let a = angle.trim()
  if (lg && a.toLowerCase().startsWith(lg.toLowerCase())) {
    a = a.slice(lg.length).replace(/^[\s:·-]+/, '').trim()
  }
  return a
}

export function ArticleInteractiveView({ article, sportSlug, sportName, coverUrl }: Props) {
  const { lang, isPl, toggleLang, t } = useLang()
  const { fmtOdds } = useOddsFormat()
  const [copied, setCopied] = useState(false)

  // Hydrate fresh bilingual/live copy from API if static article lacks `pl`
  const { data: liveArticle } = useQuery({
    queryKey: ['article-slug', article.slug],
    queryFn: () => getArticleBySlug(article.slug),
    staleTime: 180_000,
    retry: 0,
  })

  const mergedPl: EditorialArticleLocale | null =
    (liveArticle?.pl && liveArticle.pl.headline ? liveArticle.pl : null) ??
    (article.pl && article.pl.headline ? article.pl : null)

  const usePl = isPl && Boolean(mergedPl)

  const headline = (usePl ? mergedPl?.headline : liveArticle?.headline) || article.headline
  const deck = (usePl ? mergedPl?.deck : liveArticle?.deck) || article.deck
  const quickVerdict =
    (usePl ? mergedPl?.quickVerdict : liveArticle?.quickVerdict) ||
    article.quickVerdict ||
    ''
  const riskNote =
    (usePl ? mergedPl?.riskNote : liveArticle?.riskNote) ||
    article.riskNote ||
    ''
  const takeaways =
    (usePl && mergedPl?.keyTakeaways?.length ? mergedPl.keyTakeaways : null) ??
    (liveArticle?.keyTakeaways?.length ? liveArticle.keyTakeaways : null) ??
    article.keyTakeaways ??
    []
  const rawSections =
    (usePl && mergedPl?.sections?.length ? mergedPl.sections : null) ??
    (liveArticle?.sections?.length ? liveArticle.sections : null) ??
    article.sections ??
    []
  const verdictSummary =
    (usePl ? mergedPl?.verdictSummary : liveArticle?.verdictSummary) ||
    article.verdictSummary ||
    ''

  // Strip duplicate verdict paragraph if an older article repeated it inside its last section
  const sections = rawSections.filter((sec) => {
    if (!verdictSummary) return true
    const joined = (sec.paragraphs || []).join(' ').trim()
    return joined !== verdictSummary.trim()
  })

  const mp = liveArticle?.modelPick ?? article.modelPick
  const grade = (mp?.grade || '').toUpperCase()
  const isGradeA = grade === 'A' && Boolean(mp?.locked ?? true)
  const keyMetrics = (liveArticle?.keyMetrics ?? article.keyMetrics ?? []).filter(
    (m) => m.label.toLowerCase() !== 'lineup alerts',
  )
  const angle = cleanAngle(
    article.league,
    (usePl ? mergedPl?.tacticalAngle : liveArticle?.tacticalAngle) || article.tacticalAngle,
  )

  const handleShare = async () => {
    const url = typeof window !== 'undefined'
      ? `${window.location.origin}/analysis/${encodeURIComponent(article.slug)}`
      : `https://picklypro.com/analysis/${article.slug}`
    try {
      await navigator.clipboard.writeText(url)
      setCopied(true)
      toast.success(t('Link do artykułu skopiowany', 'Article link copied'))
      setTimeout(() => setCopied(false), 2000)
    } catch {
      toast.error(t('Nie udało się skopiować linku', 'Could not copy link'))
    }
  }

  return (
    <div className="space-y-6">
      {/* Top Breadcrumb + Action Bar (Share + Save Pick + PL/EN switch) */}
      <nav
        aria-label="Breadcrumb"
        className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground"
      >
        <div className="flex flex-wrap items-center gap-1.5">
          <Link
            href="/analysis"
            className="inline-flex items-center gap-1.5 rounded-md border border-border bg-card px-2.5 py-1 text-xs font-medium text-foreground hover:bg-accent transition-colors"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            {t('Wszystkie analizy', 'All Previews')}
          </Link>
          {sportSlug && sportName && (
            <>
              <span>/</span>
              <Link href={`/sports/${sportSlug}`} className="hover:text-foreground transition-colors">
                {sportName}
              </Link>
            </>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            translate="no"
            onClick={toggleLang}
            className="notranslate inline-flex h-7 items-center rounded-md border border-border bg-panel px-2 font-mono text-[11px] font-bold text-foreground hover:bg-panel-hover"
            title={t('Przełącz język artykułu PL/EN', 'Switch article language PL/EN')}
          >
            <span className={lang === 'pl' ? 'text-primary' : 'text-muted-foreground'}>PL</span>
            <span className="mx-0.5 text-muted-foreground/50">/</span>
            <span className={lang === 'en' ? 'text-primary' : 'text-muted-foreground'}>EN</span>
          </button>

          <Button type="button" variant="outline" size="sm" onClick={handleShare} className="h-7 gap-1.5 px-2.5 text-xs">
            {copied ? <Check className="h-3.5 w-3.5 text-emerald-500" /> : <Share2 className="h-3.5 w-3.5" />}
            {copied ? t('Skopiowano', 'Copied') : t('Udostępnij', 'Share')}
          </Button>

          {mp && !isGradeA && mp.pickLabel && (
            <AddToPicksButton
              homeTeam={article.home}
              awayTeam={article.away}
              matchDate={article.date}
              matchTime={article.time}
              sport={article.sport}
              league={article.league}
              selection={mp.pickLabel}
              odds={typeof mp.odds === 'number' ? mp.odds : 1.85}
              notes="Match Analysis"
              compact
            />
          )}
        </div>
      </nav>

      {/* Header */}
      <header className="space-y-4">
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="inline-flex items-center gap-1 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-0.5 font-medium text-emerald-500">
            <Newspaper className="h-3.5 w-3.5" /> {t('Analiza meczowa', 'Match Briefing')}
          </span>
          <span className="rounded-full border border-border bg-card px-2.5 py-0.5 font-medium text-foreground">
            {article.league}
          </span>
          {angle && (
            <span className="rounded-full border border-cobalt-solid/40 bg-cobalt-tint px-2.5 py-0.5 font-medium text-on-cobalt-tint">
              {angle}
            </span>
          )}
          {grade && (
            <span className="rounded-full border border-amber-500/30 bg-amber-500/10 px-2.5 py-0.5 font-semibold text-amber-500">
              Grade {grade}
            </span>
          )}
        </div>

        <h1 className="text-2xl sm:text-4xl font-bold tracking-tight text-foreground leading-tight">
          {headline}
        </h1>

        <p className="text-sm sm:text-base text-muted-foreground leading-relaxed">
          {deck}
        </p>

        <div className="flex flex-wrap items-center gap-4 border-y border-border/70 py-2.5 text-xs text-muted-foreground">
          <span className="inline-flex items-center gap-1.5">
            <Calendar className="h-3.5 w-3.5" />
            {t('Data meczu', 'Match date')}: {article.date}
            {article.time ? ` (${article.time} UTC)` : ''}
          </span>
          <span className="inline-flex items-center gap-1.5">
            <Clock className="h-3.5 w-3.5" /> {article.readingTimeMin ?? 2} min
          </span>
        </div>

        {/* TL;DR Quick Verdict Card right upfront (scannable in 5 seconds!) */}
        {quickVerdict && (
          <div className="rounded-xl border border-ev-solid/45 bg-ev-tint/35 p-4 space-y-2">
            <div className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-on-ev-tint">
              <Sparkles className="h-3.5 w-3.5" />
              {t('Wniosek w 5 sekund', 'Quick Verdict')}
            </div>
            <p className="text-sm sm:text-base font-medium leading-relaxed text-foreground">
              {quickVerdict}
            </p>
          </div>
        )}

        {coverUrl && (
          <div className="overflow-hidden rounded-xl border border-border bg-card">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={coverUrl}
              alt={`${article.home} vs ${article.away} ${article.league} preview`}
              className="aspect-[16/9] w-full object-cover"
              loading="eager"
            />
          </div>
        )}
      </header>

      {/* Key Metrics */}
      {keyMetrics.length > 0 && (
        <section aria-label="Key match metrics" className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          {keyMetrics.slice(0, 4).map((metric) => (
            <div key={metric.label} className="rounded-xl border border-border bg-card p-3.5">
              <p className="text-[11px] font-medium uppercase tracking-wider text-muted-foreground">
                {metric.label}
              </p>
              <p className="mt-1 text-sm sm:text-base font-bold text-foreground tabular-nums">
                {metric.value}
              </p>
            </div>
          ))}
        </section>
      )}

      {/* Key Takeaways */}
      {takeaways.length > 0 && (
        <section className="rounded-xl border border-border bg-card/80 p-5 space-y-3">
          <h2 className="text-sm sm:text-base font-bold text-foreground flex items-center gap-2">
            <TrendingUp className="h-4 w-4 text-emerald-500" />
            {t('Najważniejsze fakty przed meczem', 'Key Matchup Takeaways')}
          </h2>
          <ul className="space-y-2 text-sm text-foreground/90">
            {takeaways.map((point, idx) => (
              <li key={idx} className="flex items-start gap-2.5 leading-relaxed">
                <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-emerald-500" />
                <span>{point}</span>
              </li>
            ))}
          </ul>
        </section>
      )}

      {/* Model Pick / Grade A Box */}
      {mp && (
        <section className="rounded-xl border border-border bg-card p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              {isGradeA ? (
                <Lock className="h-4 w-4 text-amber-500" />
              ) : (
                <ShieldCheck className="h-4 w-4 text-emerald-500" />
              )}
              <h2 className="text-base font-bold text-foreground">
                {isGradeA
                  ? t('Typ Grade A (PicklyPro Pass)', 'High-Conviction Grade A Selection (Pro)')
                  : t(`Wskazanie modelu (Grade ${grade || 'B'})`, `Model Signal (Grade ${grade || 'B'})`)}
              </h2>
            </div>
            {mp.bookmaker && (
              <span className="text-xs uppercase tracking-wider text-muted-foreground">
                {t('Rynek', 'Benchmark')}: {mp.bookmaker}
              </span>
            )}
          </div>

          {isGradeA ? (
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 rounded-lg border border-amber-500/30 bg-amber-500/10 p-4">
              <div className="space-y-1">
                <p className="text-sm font-semibold text-foreground">
                  {t(
                    'Dokładny kierunek, kurs i przewaga typu Grade A są odblokowane dla posiadaczy PicklyPro Pass przed meczem.',
                    'This Grade A pick direction, exact price, and edge are reserved for PicklyPro Pass members before kick-off.',
                  )}
                </p>
              </div>
              <Link
                href="/pricing"
                className="inline-flex shrink-0 items-center justify-center gap-1.5 rounded-lg bg-amber-500 px-4 py-2 text-xs font-bold text-black hover:bg-amber-400 transition-colors"
              >
                <Crown className="h-3.5 w-3.5" /> {t('Odblokuj Grade A', 'Unlock PicklyPro Pass')}
              </Link>
            </div>
          ) : (
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between rounded-lg border border-border/80 bg-background/60 p-4 text-sm">
              <div className="grid flex-1 gap-3 sm:grid-cols-3">
                <div>
                  <p className="text-xs text-muted-foreground">{t('Typ', 'Pick')}</p>
                  <p className="font-bold text-foreground font-mono">
                    {mp.pickLabel || mp.market || 'Model lean'}
                  </p>
                </div>
                <div>
                  <p className="text-xs text-muted-foreground">{t('Kurs', 'Benchmark Odds')}</p>
                  <p className="font-bold text-foreground font-mono">
                    {typeof mp.odds === 'number' ? fmtOdds(mp.odds) : t('Kurs live', 'Live market')}
                  </p>
                </div>
                <div>
                  <p className="text-xs text-muted-foreground">{t('Przewaga', 'Edge')}</p>
                  <p className="font-bold text-emerald-500 font-mono">
                    {typeof mp.edgePct === 'number' && mp.edgePct > 0
                      ? `+${mp.edgePct}%`
                      : t('Zweryfikowano', 'Verified')}
                  </p>
                </div>
              </div>
              {mp.pickLabel && (
                <AddToPicksButton
                  homeTeam={article.home}
                  awayTeam={article.away}
                  matchDate={article.date}
                  matchTime={article.time}
                  sport={article.sport}
                  league={article.league}
                  selection={mp.pickLabel}
                  odds={typeof mp.odds === 'number' ? mp.odds : 1.85}
                  notes="Match Analysis"
                />
              )}
            </div>
          )}
        </section>
      )}

      {/* Readable Narrative Sections */}
      <article className="space-y-5">
        {sections.map((section) => (
          <section key={section.heading} className="space-y-2">
            <h2 className="text-lg sm:text-xl font-bold tracking-tight text-foreground">
              {section.heading}
            </h2>
            {section.paragraphs.map((paragraph, idx) => (
              <p key={idx} className="text-[15px] leading-7 text-foreground/85">
                {paragraph}
              </p>
            ))}
          </section>
        ))}

        {riskNote && !sections.some((s) => s.paragraphs.some((p) => p.includes(riskNote))) && (
          <div className="flex items-start gap-2.5 rounded-xl border border-amber-500/30 bg-amber-500/10 p-4 text-sm">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-500" />
            <p className="text-foreground/90 leading-relaxed">{riskNote}</p>
          </div>
        )}

        {verdictSummary && (
          <section className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-5 space-y-1.5">
            <h2 className="text-sm font-bold uppercase tracking-wider text-emerald-500">
              {t('Podsumowanie PicklyPro', 'PicklyPro Bottom Line')}
            </h2>
            <p className="text-sm sm:text-base leading-relaxed text-foreground">
              {verdictSummary}
            </p>
          </section>
        )}
      </article>

      <ArticleProofStrip />
    </div>
  )
}
