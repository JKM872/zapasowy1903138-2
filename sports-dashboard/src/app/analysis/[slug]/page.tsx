import type { Metadata } from 'next'
import Link from 'next/link'
import { notFound } from 'next/navigation'
import { ArrowRight } from 'lucide-react'
import {
  SITE_ORIGIN,
  getRelatedStaticArticles,
  getSeoSport,
  getStaticArticleBySlug,
  getStaticArticles,
  staticCoverUrl,
  type StaticArticle,
} from '@/lib/staticArticles'
import { ArticleInteractiveView } from '@/components/analysis/ArticleInteractiveView'
import { FreePickNewsletterBox } from '@/components/shared/FreePickNewsletterBox'

export const dynamic = 'force-static'
export const dynamicParams = false

interface ArticlePageProps {
  params: Promise<{ slug: string }>
}

export async function generateStaticParams(): Promise<Array<{ slug: string }>> {
  return getStaticArticles().map((article) => ({ slug: article.slug }))
}

const MONTHS_SHORT = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

function formatShortDate(isoDate?: string): string {
  if (!isoDate) return ''
  const m = isoDate.match(/^(\d{4})-(\d{2})-(\d{2})/)
  if (!m) return ''
  const monthIdx = Number(m[2]) - 1
  const day = Number(m[3])
  if (monthIdx < 0 || monthIdx > 11 || !day) return ''
  return `${MONTHS_SHORT[monthIdx]} ${day}`
}

function buildSeoTitle(article: StaticArticle): string {
  const matchup = `${article.home} vs ${article.away}`.trim()
  const shortDate = formatShortDate(article.date)
  const dateSuffix = shortDate ? ` (${shortDate})` : ''
  if (matchup.length <= 34) {
    return `${matchup} Prediction, Odds & Picks${dateSuffix}`
  }
  return `${matchup} Prediction & Odds${dateSuffix}`
}

function buildArticleDescription(article: StaticArticle): string {
  const sportLabel = getSeoSport(article.sport)?.name ?? article.sport
  const shortDate = formatShortDate(article.date)
  const datePart = shortDate ? `, ${shortDate}` : ''
  const candidate = `${article.home} vs ${article.away} (${sportLabel}${datePart}) prediction, sharp odds, recent form, H2H trends, and PicklyPro model read.`
  if (candidate.length <= 160) return candidate
  return `${candidate.slice(0, 157)}...`
}

export async function generateMetadata({ params }: ArticlePageProps): Promise<Metadata> {
  const { slug } = await params
  const article = getStaticArticleBySlug(slug)
  if (!article) {
    return {
      title: 'Match Analysis Preview',
      robots: { index: false, follow: false },
    }
  }

  const canonicalPath = `/analysis/${article.slug}`
  const canonicalUrl = `${SITE_ORIGIN}${canonicalPath}`
  const coverUrl = staticCoverUrl(article.slug, article.coverPath)
  const seoTitle = buildSeoTitle(article)
  const description = buildArticleDescription(article)
  const sportLabel = getSeoSport(article.sport)?.name ?? article.sport

  return {
    title: seoTitle,
    description,
    keywords: [
      `${article.home} vs ${article.away}`,
      `${article.home} vs ${article.away} prediction`,
      `${article.home} vs ${article.away} odds`,
      `${article.league} picks`,
      `${sportLabel} analytics`,
      'PicklyPro match analysis',
    ],
    alternates: { canonical: canonicalPath },
    openGraph: {
      type: 'article',
      url: canonicalUrl,
      title: `${seoTitle} | PicklyPro`,
      description,
      publishedTime: article.publishedAt,
      section: article.league,
      tags: [sportLabel, article.league, article.home, article.away],
      images: coverUrl
        ? [{ url: coverUrl, width: 1280, height: 720, alt: seoTitle }]
        : [{ url: `${SITE_ORIGIN}/og-image.png`, width: 1200, height: 630, alt: seoTitle }],
    },
    twitter: {
      card: 'summary_large_image',
      title: `${seoTitle} | PicklyPro`,
      description,
      images: [coverUrl || `${SITE_ORIGIN}/og-image.png`],
    },
  }
}

function buildArticleSchemaGraph(article: StaticArticle) {
  const articleUrl = `${SITE_ORIGIN}/analysis/${article.slug}`
  const coverUrl = staticCoverUrl(article.slug, article.coverPath) || `${SITE_ORIGIN}/og-image.png`
  const sportInfo = getSeoSport(article.sport)
  const sportLabel = sportInfo?.name ?? article.sport
  const startDate = article.date && article.time ? `${article.date}T${article.time}:00Z` : article.date

  const newsArticle = {
    '@type': 'NewsArticle',
    '@id': `${articleUrl}#article`,
    mainEntityOfPage: articleUrl,
    headline: article.headline,
    description: buildArticleDescription(article),
    image: [coverUrl],
    datePublished: article.publishedAt,
    dateModified: article.publishedAt,
    articleSection: `${sportLabel} / ${article.league}`,
    author: {
      '@type': 'Organization',
      name: 'PicklyPro Analytics Desk',
      url: SITE_ORIGIN,
    },
    publisher: {
      '@type': 'Organization',
      name: 'PicklyPro',
      url: SITE_ORIGIN,
      logo: {
        '@type': 'ImageObject',
        url: `${SITE_ORIGIN}/pickly-icon-512.png`,
      },
    },
  }

  const sportsEvent = {
    '@type': 'SportsEvent',
    '@id': `${articleUrl}#event`,
    name: `${article.home} vs ${article.away}`,
    sport: sportLabel,
    startDate,
    eventStatus: 'https://schema.org/EventScheduled',
    homeTeam: {
      '@type': 'SportsTeam',
      name: article.home,
    },
    awayTeam: {
      '@type': 'SportsTeam',
      name: article.away,
    },
    superEvent: {
      '@type': 'SportsOrganization',
      name: article.league,
    },
  }

  const breadcrumbList = {
    '@type': 'BreadcrumbList',
    itemListElement: [
      {
        '@type': 'ListItem',
        position: 1,
        name: 'Home',
        item: SITE_ORIGIN,
      },
      {
        '@type': 'ListItem',
        position: 2,
        name: 'Match Analysis',
        item: `${SITE_ORIGIN}/analysis`,
      },
      ...(sportInfo
        ? [
            {
              '@type': 'ListItem',
              position: 3,
              name: sportInfo.name,
              item: `${SITE_ORIGIN}/sports/${sportInfo.slug}`,
            },
            {
              '@type': 'ListItem',
              position: 4,
              name: `${article.home} vs ${article.away}`,
              item: articleUrl,
            },
          ]
        : [
            {
              '@type': 'ListItem',
              position: 3,
              name: `${article.home} vs ${article.away}`,
              item: articleUrl,
            },
          ]),
    ],
  }

  return {
    '@context': 'https://schema.org',
    '@graph': [newsArticle, sportsEvent, breadcrumbList],
  }
}

export default async function StaticAnalysisArticlePage({ params }: ArticlePageProps) {
  const { slug } = await params
  const article = getStaticArticleBySlug(slug)
  if (!article) {
    notFound()
  }

  const sportInfo = getSeoSport(article.sport)
  const coverUrl = staticCoverUrl(article.slug, article.coverPath)
  const related = getRelatedStaticArticles(article, 4)
  const schemaGraph = buildArticleSchemaGraph(article)

  return (
    <div className="mx-auto max-w-4xl space-y-6 px-3 py-6 sm:px-4">
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(schemaGraph) }}
      />

      <ArticleInteractiveView
        article={article}
        sportSlug={sportInfo?.slug}
        sportName={sportInfo?.name}
        coverUrl={coverUrl}
      />

      {/* Daily Free Pick Lead Capture */}
      <FreePickNewsletterBox source="article" />

      {/* Explore Tools CTA */}
      <section className="rounded-xl border border-border bg-card p-5 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div className="space-y-1">
          <p className="text-sm font-bold text-foreground">Track live odds &amp; public settlement</p>
          <p className="text-xs text-muted-foreground">
            Compare live Over/Under hit rates, dropping odds alerts, and full closing line value history across all 9 sports.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link
            href="/top"
            className="rounded-lg border border-border px-3 py-1.5 text-xs font-medium text-foreground hover:bg-accent transition-colors"
          >
            Top Picks
          </Link>
          <Link
            href="/totals"
            className="rounded-lg border border-border px-3 py-1.5 text-xs font-medium text-foreground hover:bg-accent transition-colors"
          >
            Lines &amp; Totals
          </Link>
          <Link
            href="/stats"
            className="rounded-lg border border-border px-3 py-1.5 text-xs font-medium text-foreground hover:bg-accent transition-colors"
          >
            Public Stats
          </Link>
        </div>
      </section>

      {/* Related Previews */}
      {related.length > 0 && (
        <section className="space-y-3 pt-2">
          <div className="flex items-center justify-between">
            <h2 className="text-lg font-bold text-foreground">Related Match Previews</h2>
            <Link
              href={sportInfo ? `/sports/${sportInfo.slug}` : '/analysis'}
              className="inline-flex items-center gap-1 text-xs font-medium text-emerald-500 hover:underline"
            >
              More previews <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            {related.map((item) => (
              <Link
                key={item.slug}
                href={`/analysis/${item.slug}`}
                className="group rounded-xl border border-border bg-card p-4 transition-colors hover:border-emerald-500/40"
              >
                <div className="flex items-center justify-between gap-2 text-[11px] text-muted-foreground">
                  <span className="font-medium text-foreground">{item.league}</span>
                  <span>{item.date}</span>
                </div>
                <h3 className="mt-1.5 text-sm font-bold text-foreground group-hover:text-emerald-500 transition-colors line-clamp-2">
                  {item.headline}
                </h3>
                <p className="mt-1 text-xs text-muted-foreground line-clamp-2">{item.deck}</p>
              </Link>
            ))}
          </div>
        </section>
      )}

      <p className="text-[11px] text-muted-foreground pt-2 border-t border-border/60">
        Analytics and statistical benchmarks only. PicklyPro is not a bookmaker and does not accept wagers.
      </p>
    </div>
  )
}
