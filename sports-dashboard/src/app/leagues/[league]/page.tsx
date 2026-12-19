import type { Metadata } from 'next'
import Link from 'next/link'
import { notFound } from 'next/navigation'
import {
  ArrowRight,
  BarChart3,
  Calculator,
  Crown,
  Flame,
  Newspaper,
  ShieldCheck,
  TrendingDown,
  Trophy,
} from 'lucide-react'
import { SEO_LEAGUES, getSeoLeague, getStaticArticlesByLeague } from '@/lib/seoLeagues'
import { SITE_ORIGIN, staticCoverUrl } from '@/lib/staticArticles'
import { ArticleProofStrip } from '@/components/analysis/ArticleProofStrip'
import { FreePickNewsletterBox } from '@/components/shared/FreePickNewsletterBox'

export const dynamic = 'force-static'
export const dynamicParams = false

interface LeaguePageProps {
  params: Promise<{ league: string }>
}

export async function generateStaticParams(): Promise<Array<{ league: string }>> {
  return SEO_LEAGUES.map((item) => ({ league: item.slug }))
}

export async function generateMetadata({ params }: LeaguePageProps): Promise<Metadata> {
  const { league: slug } = await params
  const info = getSeoLeague(slug)
  if (!info) {
    return { title: 'League Analytics', robots: { index: false, follow: false } }
  }
  const canonicalPath = `/leagues/${info.slug}`
  return {
    title: info.metaTitle,
    description: info.metaDescription,
    keywords: [
      `${info.name} picks`,
      `${info.name} predictions today`,
      `${info.name} odds`,
      `${info.name} Over Under stats`,
      'PicklyPro',
    ],
    alternates: { canonical: canonicalPath },
    openGraph: {
      type: 'website',
      url: `${SITE_ORIGIN}${canonicalPath}`,
      title: `${info.metaTitle} | PicklyPro`,
      description: info.metaDescription,
      siteName: 'PicklyPro',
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

export default async function LeagueHubPage({ params }: LeaguePageProps) {
  const { league: slug } = await params
  const info = getSeoLeague(slug)
  if (!info) {
    notFound()
  }

  const { articles, isFallback } = getStaticArticlesByLeague(info)
  const pageUrl = `${SITE_ORIGIN}/leagues/${info.slug}`

  const schemaGraph = {
    '@context': 'https://schema.org',
    '@graph': [
      {
        '@type': 'CollectionPage',
        '@id': `${pageUrl}#collection`,
        url: pageUrl,
        name: info.headline,
        description: info.metaDescription,
        isPartOf: { '@id': `${SITE_ORIGIN}/#website` },
        mainEntity: {
          '@type': 'ItemList',
          itemListElement: articles.map((art, index) => ({
            '@type': 'ListItem',
            position: index + 1,
            url: `${SITE_ORIGIN}/analysis/${art.slug}`,
            name: art.headline,
          })),
        },
      },
      {
        '@type': 'BreadcrumbList',
        itemListElement: [
          { '@type': 'ListItem', position: 1, name: 'Home', item: SITE_ORIGIN },
          { '@type': 'ListItem', position: 2, name: info.sportName, item: `${SITE_ORIGIN}/sports/${info.sportSlug}` },
          { '@type': 'ListItem', position: 3, name: info.name, item: pageUrl },
        ],
      },
      {
        '@type': 'FAQPage',
        mainEntity: info.faqs.map((faq) => ({
          '@type': 'Question',
          name: faq.question,
          acceptedAnswer: { '@type': 'Answer', text: faq.answer },
        })),
      },
    ],
  }

  return (
    <div className="mx-auto max-w-6xl space-y-8 px-3 py-6 sm:px-4">
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(schemaGraph) }}
      />

      <nav aria-label="Breadcrumb" className="flex flex-wrap items-center gap-1.5 text-xs text-muted-foreground">
        <Link href="/" className="hover:text-foreground transition-colors">Home</Link>
        <span>/</span>
        <Link href={`/sports/${info.sportSlug}`} className="hover:text-foreground transition-colors">
          {info.sportName}
        </Link>
        <span>/</span>
        <span className="font-medium text-foreground">{info.name}</span>
      </nav>

      <header className="rounded-2xl border border-border bg-card p-6 sm:p-8 space-y-5">
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-3 py-0.5 font-semibold text-emerald-500">
            <Trophy className="h-3.5 w-3.5" /> {info.name} Analytics Hub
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
            href="/tools"
            className="inline-flex items-center gap-1.5 rounded-lg border border-border px-3.5 py-2 text-xs font-medium text-foreground hover:bg-accent transition-colors"
          >
            <Calculator className="h-3.5 w-3.5" /> Free Calculators
          </Link>
          <Link
            href="/pricing"
            className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-3.5 py-2 text-xs font-medium text-emerald-500 hover:bg-emerald-500/20 transition-colors"
          >
            <Crown className="h-3.5 w-3.5" /> PicklyPro Pass
          </Link>
        </div>
      </header>

      <ArticleProofStrip />

      <section className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-xl font-bold text-foreground">
              {isFallback
                ? `Latest ${info.sportName} Match Previews`
                : `Latest ${info.name} Match Previews (${articles.length})`}
            </h2>
            <p className="text-xs text-muted-foreground mt-0.5">
              Pre-match statistical briefings, 10-match line coverage, and closing line context.
            </p>
          </div>
          <Link
            href="/analysis"
            className="inline-flex items-center gap-1 text-xs font-medium text-emerald-500 hover:underline"
          >
            All Match Previews <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>

        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {articles.map((art) => {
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
                    <span className="truncate">{art.home} vs {art.away}</span>
                    <span className="shrink-0 font-medium text-emerald-500">Read</span>
                  </div>
                </div>
              </Link>
            )
          })}
        </div>
      </section>

      <FreePickNewsletterBox source="web" />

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

      <section className="rounded-xl border border-border bg-card/70 p-5 space-y-3">
        <h2 className="text-sm font-bold text-foreground">Explore Popular League Hubs</h2>
        <div className="flex flex-wrap gap-2">
          {SEO_LEAGUES.map((item) => (
            <Link
              key={item.slug}
              href={`/leagues/${item.slug}`}
              className={
                item.slug === info.slug
                  ? 'rounded-md border border-emerald-500/40 bg-emerald-500/10 px-3 py-1 text-xs font-semibold text-emerald-500'
                  : 'rounded-md border border-border px-3 py-1 text-xs text-muted-foreground hover:text-foreground hover:bg-accent transition-colors'
              }
            >
              {item.shortName}
            </Link>
          ))}
          <Link
            href={`/sports/${info.sportSlug}`}
            className="rounded-md border border-border px-3 py-1 text-xs text-muted-foreground hover:text-foreground hover:bg-accent transition-colors"
          >
            All {info.sportName}
          </Link>
        </div>
      </section>
    </div>
  )
}
