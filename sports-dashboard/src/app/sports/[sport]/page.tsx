import type { Metadata } from 'next'
import Link from 'next/link'
import { notFound } from 'next/navigation'
import {
  ArrowRight,
  BarChart3,
  Crown,
  Flame,
  Newspaper,
  ShieldCheck,
  TrendingDown,
  Trophy,
} from 'lucide-react'
import {
  SEO_SPORTS,
  SITE_ORIGIN,
  getSeoSport,
  getStaticArticles,
  getStaticArticlesBySport,
  staticCoverUrl,
  type SeoSportInfo,
  type StaticArticle,
} from '@/lib/staticArticles'

export const dynamic = 'force-static'
export const dynamicParams = false

interface SportPageProps {
  params: Promise<{ sport: string }>
}

export async function generateStaticParams(): Promise<Array<{ sport: string }>> {
  return SEO_SPORTS.map((s) => ({ sport: s.slug }))
}

export async function generateMetadata({ params }: SportPageProps): Promise<Metadata> {
  const { sport: slug } = await params
  const info = getSeoSport(slug)
  if (!info) {
    return {
      title: 'Sports Analytics',
      robots: { index: false, follow: false },
    }
  }

  const canonicalPath = `/sports/${info.slug}`
  const canonicalUrl = `${SITE_ORIGIN}${canonicalPath}`

  return {
    title: info.metaTitle,
    description: info.metaDescription,
    keywords: [
      `${info.name} picks`,
      `${info.name} odds`,
      `${info.name} Over Under stats`,
      `${info.name} dropping odds`,
      'PicklyPro',
    ],
    alternates: { canonical: canonicalPath },
    openGraph: {
      type: 'website',
      url: canonicalUrl,
      title: `${info.metaTitle} | PicklyPro`,
      description: info.metaDescription,
      images: [{ url: `${SITE_ORIGIN}/og-image.png`, width: 1200, height: 630, alt: info.headline }],
    },
    twitter: {
      card: 'summary_large_image',
      title: `${info.metaTitle} | PicklyPro`,
      description: info.metaDescription,
      images: [`${SITE_ORIGIN}/og-image.png`],
    },
  }
}

function buildSportSchemaGraph(info: SeoSportInfo, articles: StaticArticle[]) {
  const pageUrl = `${SITE_ORIGIN}/sports/${info.slug}`

  const collectionPage: Record<string, unknown> = {
    '@type': 'CollectionPage',
    '@id': `${pageUrl}#collection`,
    url: pageUrl,
    name: info.headline,
    description: info.metaDescription,
    isPartOf: {
      '@id': `${SITE_ORIGIN}/#website`,
    },
  }

  if (articles.length > 0) {
    collectionPage.mainEntity = {
      '@type': 'ItemList',
      itemListElement: articles.slice(0, 12).map((art, index) => ({
        '@type': 'ListItem',
        position: index + 1,
        url: `${SITE_ORIGIN}/analysis/${art.slug}`,
        name: art.headline,
      })),
    }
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
        name: info.name,
        item: pageUrl,
      },
    ],
  }

  const faqPage = {
    '@type': 'FAQPage',
    mainEntity: info.faqs.map((faq) => ({
      '@type': 'Question',
      name: faq.question,
      acceptedAnswer: {
        '@type': 'Answer',
        text: faq.answer,
      },
    })),
  }

  return {
    '@context': 'https://schema.org',
    '@graph': [collectionPage, breadcrumbList, faqPage],
  }
}

export default async function SportLandingPage({ params }: SportPageProps) {
  const { sport: slug } = await params
  const info = getSeoSport(slug)
  if (!info) {
    notFound()
  }

  const sportArticles = getStaticArticlesBySport(info.slug)
  const fallbackArticles = sportArticles.length > 0 ? [] : getStaticArticles().slice(0, 4)
  const schemaGraph = buildSportSchemaGraph(info, sportArticles)

  return (
    <div className="mx-auto max-w-6xl space-y-8 px-3 py-6 sm:px-4">
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(schemaGraph) }}
      />

      {/* Breadcrumbs */}
      <nav aria-label="Breadcrumb" className="flex flex-wrap items-center gap-1.5 text-xs text-muted-foreground">
        <Link href="/" className="hover:text-foreground transition-colors">
          Home
        </Link>
        <span>/</span>
        <Link href="/analysis" className="hover:text-foreground transition-colors">
          Analysis
        </Link>
        <span>/</span>
        <span className="font-medium text-foreground">{info.name}</span>
      </nav>

      {/* Hero Section */}
      <header className="rounded-2xl border border-border bg-card p-6 sm:p-8 space-y-5">
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-3 py-0.5 font-semibold text-emerald-500">
            <Trophy className="h-3.5 w-3.5" /> {info.name} Hub
          </span>
          <span className="inline-flex items-center gap-1.5 rounded-full border border-border px-2.5 py-0.5 text-muted-foreground">
            <ShieldCheck className="h-3.5 w-3.5 text-emerald-500" /> Timestamped Public Settlement
          </span>
        </div>

        <div className="space-y-3 max-w-4xl">
          <h1 className="text-2xl sm:text-4xl font-bold tracking-tight text-foreground leading-tight">
            {info.headline}
          </h1>
          <p className="text-sm sm:text-base text-muted-foreground leading-relaxed">
            {info.intro}
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          {info.markets.map((market) => (
            <span
              key={market}
              className="rounded-md border border-border/80 bg-background/60 px-2.5 py-1 text-xs font-medium text-foreground"
            >
              {market}
            </span>
          ))}
        </div>

        <div className="flex flex-wrap gap-2 pt-1">
          <Link
            href="/top"
            className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-500 px-3.5 py-2 text-xs font-semibold text-slate-950 hover:bg-emerald-400 transition-colors"
          >
            <Flame className="h-3.5 w-3.5" /> Live Top Picks
          </Link>
          <Link
            href="/totals"
            className="inline-flex items-center gap-1.5 rounded-lg border border-border px-3.5 py-2 text-xs font-medium text-foreground hover:bg-accent transition-colors"
          >
            <BarChart3 className="h-3.5 w-3.5" /> Lines &amp; Totals
          </Link>
          <Link
            href="/dropping-odds"
            className="inline-flex items-center gap-1.5 rounded-lg border border-border px-3.5 py-2 text-xs font-medium text-foreground hover:bg-accent transition-colors"
          >
            <TrendingDown className="h-3.5 w-3.5" /> Dropping Odds
          </Link>
          <Link
            href="/stats"
            className="inline-flex items-center gap-1.5 rounded-lg border border-border px-3.5 py-2 text-xs font-medium text-foreground hover:bg-accent transition-colors"
          >
            Public Stats
          </Link>
          <Link
            href="/pricing"
            className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-3.5 py-2 text-xs font-medium text-emerald-500 hover:bg-emerald-500/20 transition-colors"
          >
            <Crown className="h-3.5 w-3.5" /> PicklyPro Pass
          </Link>
        </div>
      </header>

      {/* Editorial Previews for this Sport */}
      <section className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-xl font-bold text-foreground">
              {sportArticles.length > 0
                ? `Latest ${info.name} Match Previews (${sportArticles.length})`
                : `Latest Multi-Sport Match Briefings`}
            </h2>
            <p className="text-xs text-muted-foreground mt-0.5">
              {sportArticles.length > 0
                ? `Pre-match H2H coverage, pricing comparisons, and calibrated model reads for ${info.name}.`
                : `Live ${info.name} odds and totals appear on the main dashboard. Explore recent editorial match previews below.`}
            </p>
          </div>
          <Link
            href="/analysis"
            className="inline-flex items-center gap-1 text-xs font-medium text-emerald-500 hover:underline"
          >
            Full Newsroom <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>

        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {(sportArticles.length > 0 ? sportArticles : fallbackArticles).map((art) => {
            const coverUrl = staticCoverUrl(art.slug, art.coverPath)
            return (
              <Link
                key={art.slug}
                href={`/analysis/${art.slug}`}
                className="group flex flex-col overflow-hidden rounded-xl border border-border bg-card transition-colors hover:border-emerald-500/40"
              >
                {coverUrl ? (
                  <img
                    src={coverUrl}
                    alt={`${art.home} vs ${art.away}`}
                    className="aspect-[16/9] w-full object-cover"
                    loading="lazy"
                  />
                ) : (
                  <div className="flex h-28 items-center justify-between bg-gradient-to-br from-emerald-500/10 to-card px-4">
                    <span className="text-xs font-semibold text-emerald-500">{art.league}</span>
                    <Newspaper className="h-5 w-5 text-muted-foreground" />
                  </div>
                )}
                <div className="flex flex-1 flex-col justify-between gap-3 p-4">
                  <div className="space-y-2">
                    <div className="flex items-center justify-between gap-2 text-[11px] text-muted-foreground">
                      <span className="font-medium text-foreground">{art.league}</span>
                      <span>{art.date}</span>
                    </div>
                    <h3 className="text-sm font-bold leading-snug text-foreground group-hover:text-emerald-500 transition-colors line-clamp-2">
                      {art.headline}
                    </h3>
                    <p className="text-xs text-muted-foreground line-clamp-2 leading-relaxed">
                      {art.deck}
                    </p>
                  </div>
                  <div className="flex items-center justify-between border-t border-border/70 pt-2.5 text-[11px] text-muted-foreground">
                    <span className="truncate">
                      {art.home} vs {art.away}
                    </span>
                    <span className="shrink-0 font-medium text-emerald-500">Read</span>
                  </div>
                </div>
              </Link>
            )
          })}
        </div>
      </section>

      {/* FAQ Section */}
      <section className="space-y-4">
        <h2 className="text-xl font-bold text-foreground">{info.name} Analytics FAQ</h2>
        <div className="grid gap-3 md:grid-cols-3">
          {info.faqs.map((faq) => (
            <div key={faq.question} className="rounded-xl border border-border bg-card p-4 space-y-2">
              <h3 className="text-sm font-semibold text-foreground">{faq.question}</h3>
              <p className="text-xs leading-relaxed text-muted-foreground">{faq.answer}</p>
            </div>
          ))}
        </div>
      </section>

      {/* Cross-links to all 9 Sports */}
      <section className="rounded-xl border border-border bg-card/70 p-5 space-y-3">
        <h2 className="text-sm font-bold text-foreground">Explore All 9 Sports on PicklyPro</h2>
        <div className="flex flex-wrap gap-2">
          {SEO_SPORTS.map((item) => (
            <Link
              key={item.slug}
              href={`/sports/${item.slug}`}
              className={
                item.slug === info.slug
                  ? 'rounded-md border border-emerald-500/40 bg-emerald-500/10 px-3 py-1 text-xs font-semibold text-emerald-500'
                  : 'rounded-md border border-border px-3 py-1 text-xs text-muted-foreground hover:text-foreground hover:bg-accent transition-colors'
              }
            >
              {item.name}
            </Link>
          ))}
        </div>
      </section>
    </div>
  )
}
