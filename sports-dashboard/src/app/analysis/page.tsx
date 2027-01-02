import Link from 'next/link'
import { AnalysisClient } from './AnalysisClient'
import {
  SITE_ORIGIN,
  getStaticArticles,
  staticCoverUrl,
} from '@/lib/staticArticles'
import type { EditorialArticle } from '@/lib/api'

export const dynamic = 'force-static'

export default function AnalysisPage() {
  const staticArticles = getStaticArticles()

  const initialArticles: EditorialArticle[] = staticArticles.slice(0, 36).map((a) => ({
    id: a.id,
    slug: a.slug,
    date: a.date,
    time: a.time,
    publishedAt: a.publishedAt,
    sport: a.sport,
    league: a.league,
    home: a.home,
    away: a.away,
    headline: a.headline,
    deck: a.deck,
    tacticalAngle: a.tacticalAngle,
    quickVerdict: a.quickVerdict,
    riskNote: a.riskNote,
    keyTakeaways: a.keyTakeaways,
    sections: a.sections,
    verdictSummary: a.verdictSummary,
    pl: a.pl ?? null,
    keyMetrics: a.keyMetrics,
    coverUrl: staticCoverUrl(a.slug, a.coverPath),
    coverSource: a.coverSource ?? undefined,
    readingTimeMin: a.readingTimeMin,
    decisionManager: a.decisionManager
      ? {
          source: a.decisionManager.source,
          approveProb: a.decisionManager.approveProb ?? 0.5,
          action: a.decisionManager.action ?? 'WATCHLIST',
          trapRisk: a.decisionManager.trapRisk ?? 'low',
          editorialScore: a.decisionManager.editorialScore,
          confidence: a.decisionManager.confidence,
        }
      : null,
    modelPick: a.modelPick
      ? {
          grade: a.modelPick.grade ?? '',
          market: a.modelPick.market,
          line:
            typeof a.modelPick.line === 'number'
              ? a.modelPick.line
              : a.modelPick.line != null && !Number.isNaN(Number(a.modelPick.line))
                ? Number(a.modelPick.line)
                : null,
          bookmaker: a.modelPick.bookmaker ?? null,
          locked: Boolean(a.modelPick.locked || (a.modelPick.grade || '').toUpperCase() === 'A'),
          pickLabel:
            (a.modelPick.grade || '').toUpperCase() === 'A'
              ? undefined
              : a.modelPick.pickLabel,
          odds:
            (a.modelPick.grade || '').toUpperCase() === 'A'
              ? undefined
              : a.modelPick.odds,
          edgePct:
            (a.modelPick.grade || '').toUpperCase() === 'A'
              ? undefined
              : a.modelPick.edgePct,
          evPct:
            (a.modelPick.grade || '').toUpperCase() === 'A'
              ? undefined
              : a.modelPick.evPct,
          modelProbPct:
            (a.modelPick.grade || '').toUpperCase() === 'A'
              ? undefined
              : a.modelPick.modelProbPct,
        }
      : null,
  }))

  const collectionSchema = {
    '@context': 'https://schema.org',
    '@type': 'CollectionPage',
    '@id': `${SITE_ORIGIN}/analysis#collection`,
    url: `${SITE_ORIGIN}/analysis`,
    name: 'PicklyPro Sports Match Analysis & Pre-Match Briefings',
    description:
      'Daily data-backed sports match previews covering team form, H2H coverage, bookmaker odds, and calibrated model reads across 9 sports.',
    mainEntity: {
      '@type': 'ItemList',
      numberOfItems: initialArticles.length,
      itemListElement: initialArticles.slice(0, 20).map((art, idx) => ({
        '@type': 'ListItem',
        position: idx + 1,
        url: `${SITE_ORIGIN}/analysis/${art.slug}`,
        name: art.headline,
      })),
    },
  }

  const archiveArticles = staticArticles.slice(36, 120)

  return (
    <>
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(collectionSchema) }}
      />
      <AnalysisClient initialArticles={initialArticles} />
      {archiveArticles.length > 0 && (
        <section
          aria-label="Recent Match Previews Archive"
          className="mx-auto max-w-6xl px-3 pb-8 sm:px-4"
        >
          <div className="rounded-xl border border-border bg-card p-5 space-y-4">
            <div className="space-y-1">
              <h2 className="text-lg font-bold tracking-tight text-foreground">
                Recent Match Previews Archive
              </h2>
              <p className="text-xs text-muted-foreground">
                Browse earlier pre-match briefings and historical form breakdowns across tracked competitions.
              </p>
            </div>
            <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
              {archiveArticles.map((art) => (
                <Link
                  key={art.slug}
                  href={`/analysis/${art.slug}`}
                  className="group rounded-lg border border-border/80 bg-background/50 px-3 py-2 text-xs transition-colors hover:border-emerald-500/40 hover:bg-accent/50"
                >
                  <div className="flex items-center justify-between gap-2 text-[11px] text-muted-foreground">
                    <span className="capitalize font-medium text-emerald-500">{art.sport}</span>
                    <span className="tabular-nums">{art.date}</span>
                  </div>
                  <p className="mt-0.5 font-semibold text-foreground group-hover:text-emerald-500 transition-colors line-clamp-1">
                    {art.home} vs {art.away}
                  </p>
                  <p className="text-[11px] text-muted-foreground line-clamp-1">{art.league}</p>
                </Link>
              ))}
            </div>
          </div>
        </section>
      )}
    </>
  )
}
