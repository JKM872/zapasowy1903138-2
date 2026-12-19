import type { Metadata } from 'next'
import Link from 'next/link'
import { notFound } from 'next/navigation'
import {
  ArrowLeft,
  ArrowRight,
  Calendar,
  Clock,
  Crown,
  Lock,
  Newspaper,
  ShieldCheck,
  TrendingUp,
} from 'lucide-react'
import {
  SITE_ORIGIN,
  getRelatedStaticArticles,
  getSeoSport,
  getStaticArticleBySlug,
  getStaticArticles,
  staticCoverUrl,
  type StaticArticle,
} from '@/lib/staticArticles'
import { ArticleProofStrip } from '@/components/analysis/ArticleProofStrip'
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

function renderActionLabel(action?: string): string {
  switch ((action || '').toUpperCase()) {
    case 'PUBLISH_STRONG':
      return 'High Conviction'
    case 'PUBLISH_SOFT':
      return 'Featured Preview'
    default:
      return 'Match Briefing'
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

  const grade = (article.modelPick?.grade || '').toUpperCase()
  const isGradeA = grade === 'A' || Boolean(article.modelPick?.locked)
  const approvePct =
    typeof article.decisionManager?.approveProb === 'number'
      ? Math.round(article.decisionManager.approveProb * 100)
      : null

  return (
    <div className="mx-auto max-w-4xl space-y-6 px-3 py-6 sm:px-4">
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(schemaGraph) }}
      />

      {/* Breadcrumbs & Top Navigation */}
      <nav aria-label="Breadcrumb" className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
        <div className="flex flex-wrap items-center gap-1.5">
          <Link href="/" className="hover:text-foreground transition-colors">
            Home
          </Link>
          <span>/</span>
          <Link href="/analysis" className="hover:text-foreground transition-colors">
            Analysis
          </Link>
          {sportInfo && (
            <>
              <span>/</span>
              <Link href={`/sports/${sportInfo.slug}`} className="hover:text-foreground transition-colors">
                {sportInfo.name}
              </Link>
            </>
          )}
          <span>/</span>
          <span className="text-foreground font-medium truncate max-w-[240px]">
            {article.home} vs {article.away}
          </span>
        </div>
        <Link
          href="/analysis"
          className="inline-flex items-center gap-1.5 rounded-md border border-border px-2.5 py-1 text-xs font-medium text-foreground hover:bg-accent transition-colors"
        >
          <ArrowLeft className="h-3.5 w-3.5" /> All Previews
        </Link>
      </nav>

      {/* Article Header & Cover */}
      <header className="space-y-4">
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="inline-flex items-center gap-1 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-0.5 font-medium text-emerald-500">
            <Newspaper className="h-3.5 w-3.5" /> {renderActionLabel(article.decisionManager?.action)}
          </span>
          <span className="rounded-full border border-border bg-card px-2.5 py-0.5 font-medium text-foreground">
            {article.league}
          </span>
          {sportInfo && (
            <Link
              href={`/sports/${sportInfo.slug}`}
              className="rounded-full border border-border bg-card px-2.5 py-0.5 text-muted-foreground hover:text-foreground transition-colors"
            >
              {sportInfo.name}
            </Link>
          )}
          {grade && (
            <span className="rounded-full border border-amber-500/30 bg-amber-500/10 px-2.5 py-0.5 font-semibold text-amber-500">
              Grade {grade}
            </span>
          )}
        </div>

        <h1 className="text-2xl sm:text-4xl font-bold tracking-tight text-foreground leading-tight">
          {article.headline}
        </h1>

        <p className="text-sm sm:text-base text-muted-foreground leading-relaxed">
          {article.deck}
        </p>

        <div className="flex flex-wrap items-center gap-4 border-y border-border/70 py-2.5 text-xs text-muted-foreground">
          <span className="inline-flex items-center gap-1.5">
            <Calendar className="h-3.5 w-3.5" /> Match date: {article.date}
            {article.time ? ` (${article.time} UTC)` : ''}
          </span>
          <span className="inline-flex items-center gap-1.5">
            <Clock className="h-3.5 w-3.5" /> {article.readingTimeMin ?? 2} min read
          </span>
          {approvePct !== null && (
            <span className="inline-flex items-center gap-1.5">
              <ShieldCheck className="h-3.5 w-3.5 text-emerald-500" /> Model approval: {approvePct}%
            </span>
          )}
        </div>

        {coverUrl ? (
          <div className="overflow-hidden rounded-xl border border-border bg-card">
            <img
              src={coverUrl}
              alt={`${article.home} vs ${article.away} ${article.league} preview`}
              className="aspect-[16/9] w-full object-cover"
              loading="eager"
            />
          </div>
        ) : (
          <div className="rounded-xl border border-border bg-gradient-to-br from-emerald-500/10 via-card to-card p-6 sm:p-8">
            <p className="text-xs font-semibold uppercase tracking-wider text-emerald-500">
              {article.league} Match Briefing
            </p>
            <p className="mt-2 text-xl sm:text-2xl font-bold text-foreground">
              {article.home} vs {article.away}
            </p>
            {article.tacticalAngle && (
              <p className="mt-1 text-sm text-muted-foreground">{article.tacticalAngle}</p>
            )}
          </div>
        )}
      </header>

      {/* Verified Grade A Proof & Conversion Strip */}
      <ArticleProofStrip />

      {/* Key Metrics */}
      {article.keyMetrics && article.keyMetrics.length > 0 && (
        <section aria-label="Key match metrics" className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {article.keyMetrics.map((metric) => (
            <div key={metric.label} className="rounded-xl border border-border bg-card p-4">
              <p className="text-[11px] font-medium uppercase tracking-wider text-muted-foreground">
                {metric.label}
              </p>
              <p className="mt-1 text-base font-bold text-foreground">{metric.value}</p>
              {metric.hint && (
                <p className="mt-0.5 text-[11px] text-muted-foreground">{metric.hint}</p>
              )}
            </div>
          ))}
        </section>
      )}

      {/* Key Takeaways */}
      {article.keyTakeaways && article.keyTakeaways.length > 0 && (
        <section className="rounded-xl border border-border bg-card/70 p-5 space-y-3">
          <h2 className="text-base font-bold text-foreground flex items-center gap-2">
            <TrendingUp className="h-4 w-4 text-emerald-500" /> Key Matchup Takeaways
          </h2>
          <ul className="space-y-2 text-sm text-muted-foreground list-disc pl-5">
            {article.keyTakeaways.map((point, idx) => (
              <li key={idx} className="leading-relaxed">
                {point}
              </li>
            ))}
          </ul>
        </section>
      )}

      {/* Model Pick / Grade A Pro Paywall Box */}
      {article.modelPick && (
        <section className="rounded-xl border border-border bg-card p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              {isGradeA ? (
                <Lock className="h-4 w-4 text-amber-500" />
              ) : (
                <ShieldCheck className="h-4 w-4 text-emerald-500" />
              )}
              <h2 className="text-base font-bold text-foreground">
                {isGradeA ? 'High-Conviction Grade A Selection (Pro)' : `Model Signal (Grade ${grade || 'B'})`}
              </h2>
            </div>
            {article.modelPick.bookmaker && (
              <span className="text-xs uppercase tracking-wider text-muted-foreground">
                Benchmark: {article.modelPick.bookmaker}
              </span>
            )}
          </div>

          {isGradeA ? (
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 rounded-lg border border-amber-500/30 bg-amber-500/10 p-4">
              <div className="space-y-1">
                <p className="text-sm font-semibold text-foreground">
                  This Grade A pick direction, exact price, and edge are reserved for PicklyPro Pass members before kick-off.
                </p>
                <p className="text-xs text-muted-foreground">
                  Market tracked: {article.modelPick.market || 'Main market'}
                  {article.modelPick.line !== undefined ? ` (${article.modelPick.line})` : ''}. Public verification logs unlock automatically after settlement.
                </p>
              </div>
              <Link
                href="/pricing"
                className="inline-flex shrink-0 items-center justify-center gap-1.5 rounded-lg bg-emerald-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-emerald-400 transition-colors"
              >
                <Crown className="h-3.5 w-3.5" /> Unlock PicklyPro Pass
              </Link>
            </div>
          ) : (
            <div className="grid gap-3 sm:grid-cols-3 rounded-lg border border-border/80 bg-background/60 p-4 text-sm">
              <div>
                <p className="text-xs text-muted-foreground">Pick</p>
                <p className="font-semibold text-foreground">
                  {article.modelPick.pickLabel || article.modelPick.market || 'Model lean'}
                </p>
              </div>
              <div>
                <p className="text-xs text-muted-foreground">Benchmark Odds</p>
                <p className="font-semibold text-foreground">
                  {typeof article.modelPick.odds === 'number' ? article.modelPick.odds.toFixed(2) : 'Live market'}
                </p>
              </div>
              <div>
                <p className="text-xs text-muted-foreground">Model Prob / Edge</p>
                <p className="font-semibold text-emerald-500">
                  {typeof article.modelPick.modelProbPct === 'number' ? `${article.modelPick.modelProbPct}%` : 'Verified'}
                  {typeof article.modelPick.edgePct === 'number' ? ` (+${article.modelPick.edgePct}% edge)` : ''}
                </p>
              </div>
            </div>
          )}
        </section>
      )}

      {/* Narrative Sections */}
      <article className="space-y-6">
        {article.sections.map((section) => (
          <section key={section.heading} className="space-y-2.5">
            <h2 className="text-xl font-bold tracking-tight text-foreground">
              {section.heading}
            </h2>
            {section.paragraphs.map((paragraph, idx) => (
              <p key={idx} className="text-sm sm:text-base leading-relaxed text-muted-foreground">
                {paragraph}
              </p>
            ))}
          </section>
        ))}

        {article.verdictSummary && (
          <section className="rounded-xl border border-emerald-500/25 bg-emerald-500/5 p-5 space-y-2">
            <h2 className="text-base font-bold text-foreground">PicklyPro Verdict Summary</h2>
            <p className="text-sm leading-relaxed text-muted-foreground">
              {article.verdictSummary}
            </p>
          </section>
        )}
      </article>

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
