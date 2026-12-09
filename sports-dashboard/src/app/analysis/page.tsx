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
    keyTakeaways: a.keyTakeaways,
    sections: a.sections,
    verdictSummary: a.verdictSummary,
    keyMetrics: a.keyMetrics,
    coverUrl: staticCoverUrl(a.slug, a.coverPath),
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

  return (
    <>
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(collectionSchema) }}
      />
      <AnalysisClient initialArticles={initialArticles} />
    </>
  )
}
