import type { Metadata } from 'next'
import Link from 'next/link'
import { ArrowRight, Calculator, Crown, ShieldCheck } from 'lucide-react'
import { BETTING_TOOLS } from '@/lib/bettingTools'
import { SITE_ORIGIN } from '@/lib/staticArticles'
import { ArticleProofStrip } from '@/components/analysis/ArticleProofStrip'
import { FreePickNewsletterBox } from '@/components/shared/FreePickNewsletterBox'

export const dynamic = 'force-static'

const TITLE = 'Free Sports Betting Calculators: Odds, No-Vig, +EV, Kelly & CLV'
const DESCRIPTION =
  'Five free instant sports betting calculators by PicklyPro: American to Decimal Odds Converter, No-Vig Fair Odds, Positive EV (+EV), Quarter-Kelly Stake, and Closing Line Value (CLV).'

export const metadata: Metadata = {
  title: TITLE,
  description: DESCRIPTION,
  alternates: { canonical: '/tools' },
  openGraph: {
    type: 'website',
    url: `${SITE_ORIGIN}/tools`,
    title: `${TITLE} | PicklyPro`,
    description: DESCRIPTION,
    siteName: 'PicklyPro',
    images: [{ url: `${SITE_ORIGIN}/og-image.png`, width: 1200, height: 630, alt: TITLE }],
  },
  twitter: {
    card: 'summary_large_image',
    title: `${TITLE} | PicklyPro`,
    description: DESCRIPTION,
    images: [`${SITE_ORIGIN}/og-image.png`],
  },
}

const TOOLS_SCHEMA = {
  '@context': 'https://schema.org',
  '@graph': [
    {
      '@type': 'CollectionPage',
      '@id': `${SITE_ORIGIN}/tools#collection`,
      url: `${SITE_ORIGIN}/tools`,
      name: TITLE,
      description: DESCRIPTION,
      mainEntity: {
        '@type': 'ItemList',
        itemListElement: BETTING_TOOLS.map((tool, index) => ({
          '@type': 'ListItem',
          position: index + 1,
          name: tool.h1,
          url: `${SITE_ORIGIN}/tools/${tool.slug}`,
        })),
      },
    },
    {
      '@type': 'BreadcrumbList',
      itemListElement: [
        { '@type': 'ListItem', position: 1, name: 'Home', item: SITE_ORIGIN },
        { '@type': 'ListItem', position: 2, name: 'Calculators', item: `${SITE_ORIGIN}/tools` },
      ],
    },
  ],
}

export default function BettingToolsHubPage() {
  return (
    <div className="mx-auto max-w-6xl space-y-8 px-3 py-6 sm:px-4">
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(TOOLS_SCHEMA) }}
      />

      <header className="space-y-3">
        <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-3 py-0.5 text-xs font-semibold text-emerald-500">
          <Calculator className="h-3.5 w-3.5" /> Free Quantitative Tools
        </span>
        <h1 className="text-2xl font-bold tracking-tight text-foreground sm:text-4xl">
          Free Sports Betting Calculators
        </h1>
        <p className="max-w-3xl text-sm leading-relaxed text-muted-foreground sm:text-base">
          Use the same core probability math behind PicklyPro pre-match analysis. Convert odds, remove bookmaker vig from Pinnacle lines, measure positive expected value, size stakes with Quarter Kelly, and audit your Closing Line Value (CLV) for free.
        </p>
      </header>

      <ArticleProofStrip />

      <section aria-label="Calculator directory" className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {BETTING_TOOLS.map((tool) => (
          <Link
            key={tool.slug}
            href={`/tools/${tool.slug}`}
            className="group flex flex-col justify-between rounded-xl border border-border bg-card p-5 transition-colors hover:border-emerald-500/50"
          >
            <div className="space-y-2.5">
              <span className="inline-block rounded-full border border-border bg-background/60 px-2.5 py-0.5 text-[11px] font-medium text-emerald-500">
                {tool.badge}
              </span>
              <h2 className="text-base font-bold text-foreground group-hover:text-emerald-500 transition-colors">
                {tool.h1}
              </h2>
              <p className="text-xs leading-relaxed text-muted-foreground">
                {tool.intro}
              </p>
            </div>
            <div className="mt-4 flex items-center justify-between border-t border-border/70 pt-3 text-xs font-semibold text-emerald-500">
              <span>Open Calculator</span>
              <ArrowRight className="h-3.5 w-3.5 transition-transform group-hover:translate-x-0.5" />
            </div>
          </Link>
        ))}
      </section>

      <FreePickNewsletterBox source="web" />

      <section className="rounded-xl border border-border/80 bg-muted/30 p-5 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="space-y-1">
          <p className="flex items-center gap-1.5 text-sm font-semibold text-foreground">
            <ShieldCheck className="h-4 w-4 text-emerald-500" />
            Want automated daily +EV &amp; CLV scans across 9 sports?
          </p>
          <p className="text-xs text-muted-foreground">
            Inspect our timestamped public archive before deciding. Analytics only, not a bookmaker. 18+.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link
            href="/top"
            className="inline-flex items-center gap-1 rounded-lg border border-border bg-card px-3 py-2 text-xs font-medium text-foreground hover:bg-accent transition-colors"
          >
            Audit Top Picks <ArrowRight className="h-3.5 w-3.5" />
          </Link>
          <Link
            href="/pricing"
            className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-emerald-500 transition-colors"
          >
            <Crown className="h-3.5 w-3.5" /> PicklyPro Pass
          </Link>
        </div>
      </section>
    </div>
  )
}
