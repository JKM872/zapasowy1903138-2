import type { Metadata } from 'next'
import Link from 'next/link'
import { BarChart3, CheckCircle2, Globe, ShieldCheck, Sparkles, Target } from 'lucide-react'

export const dynamic = 'force-static'

const TITLE = 'About PicklyPro: Verified Sports Analytics & Public Audit'
const DESCRIPTION =
  'Learn how PicklyPro timestamps sports picks before kick-off, benchmarks sharp Pinnacle lines, tracks Closing Line Value (CLV), and publishes transparent ROI across 9 sports.'

export const metadata: Metadata = {
  title: TITLE,
  description: DESCRIPTION,
  alternates: { canonical: '/about' },
  openGraph: {
    url: '/about',
    title: `${TITLE} | PicklyPro`,
    description: DESCRIPTION,
    siteName: 'PicklyPro',
    type: 'website',
    images: [{ url: '/og-image.png', width: 1200, height: 630, alt: TITLE }],
  },
  twitter: {
    card: 'summary_large_image',
    title: `${TITLE} | PicklyPro`,
    description: DESCRIPTION,
    images: ['/og-image.png'],
  },
}

const ABOUT_SCHEMA = {
  '@context': 'https://schema.org',
  '@graph': [
    {
      '@type': 'AboutPage',
      '@id': 'https://picklypro.com/about#page',
      url: 'https://picklypro.com/about',
      name: TITLE,
      description: DESCRIPTION,
      isPartOf: { '@id': 'https://picklypro.com/#website' },
      about: { '@id': 'https://picklypro.com/#organization' },
    },
    {
      '@type': 'BreadcrumbList',
      itemListElement: [
        { '@type': 'ListItem', position: 1, name: 'Home', item: 'https://picklypro.com' },
        { '@type': 'ListItem', position: 2, name: 'About PicklyPro', item: 'https://picklypro.com/about' },
      ],
    },
  ],
}

export default function AboutPage() {
  return (
    <div className="mx-auto max-w-4xl space-y-8 px-3 py-8 sm:px-4">
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(ABOUT_SCHEMA) }}
      />

      <header className="space-y-3">
        <p className="text-xs font-semibold uppercase tracking-wider text-emerald-500">
          Independent Sports Analytics Platform
        </p>
        <h1 className="text-2xl font-bold tracking-tight sm:text-4xl">
          About PicklyPro
        </h1>
        <p className="text-sm leading-relaxed text-muted-foreground sm:text-base">
          PicklyPro (picklypro.com) is an independent quantitative sports analytics and odds-intelligence platform built to replace opaque, unverified tipster claims with a public, timestamped statistical ledger across 9 global sports. We do not accept bets, run a sportsbook, or earn revenue from user losses.
        </p>
      </header>

      <section className="grid gap-4 sm:grid-cols-2">
        <div className="rounded-xl border border-border bg-card p-5 space-y-2">
          <div className="flex items-center gap-2 text-sm font-semibold text-foreground">
            <ShieldCheck className="h-4 w-4 text-emerald-500" />
            Pre-Match Timestamping
          </div>
          <p className="text-xs leading-relaxed text-muted-foreground sm:text-sm">
            Every tracked signal on PicklyPro is logged automatically prior to kick-off with its UTC publication timestamp, benchmark bookmaker price, and confidence grade. Once an event finishes, the official result, Closing Line Value (CLV), and flat 1-unit ROI remain permanently visible in the public archive.
          </p>
        </div>

        <div className="rounded-xl border border-border bg-card p-5 space-y-2">
          <div className="flex items-center gap-2 text-sm font-semibold text-foreground">
            <Target className="h-4 w-4 text-emerald-500" />
            Sharp Market Benchmarking
          </div>
          <p className="text-xs leading-relaxed text-muted-foreground sm:text-sm">
            Our models anchor Over/Under totals, Both Teams to Score (BTTS), match winner probabilities, and dropping-odds alerts against sharp reference lines including Pinnacle. Measuring entry prices against closing lines provides an objective signal of long-term analytical quality.
          </p>
        </div>

        <div className="rounded-xl border border-border bg-card p-5 space-y-2">
          <div className="flex items-center gap-2 text-sm font-semibold text-foreground">
            <BarChart3 className="h-4 w-4 text-emerald-500" />
            Transparent Grade A vs Free Tiers
          </div>
          <p className="text-xs leading-relaxed text-muted-foreground sm:text-sm">
            PicklyPro separates signals by model conviction. Grade B and Grade C reads, daily schedules, multi-bookmaker odds, editorial previews, and settled historical records are available free. High-conviction Grade A selections are masked server-side before kick-off for PicklyPro Pass subscribers and audited publicly after settlement.
          </p>
        </div>

        <div className="rounded-xl border border-border bg-card p-5 space-y-2">
          <div className="flex items-center gap-2 text-sm font-semibold text-foreground">
            <Globe className="h-4 w-4 text-emerald-500" />
            9 Sports Across Europe, Americas &amp; Asia
          </div>
          <p className="text-xs leading-relaxed text-muted-foreground sm:text-sm">
            Daily automated pipelines monitor Football, Basketball, Tennis, Ice Hockey, Baseball, Volleyball, Handball, Rugby, and MMA. All kick-off times adapt to your local browser timezone and odds display in DEC, HK, MY, UK, or US format.
          </p>
        </div>
      </section>

      <section className="rounded-xl border border-border bg-card/70 p-6 space-y-4">
        <h2 className="text-lg font-bold tracking-tight text-foreground">
          Our Editorial &amp; Data Integrity Standards
        </h2>
        <ul className="space-y-2.5 text-xs leading-relaxed text-muted-foreground sm:text-sm">
          <li className="flex items-start gap-2">
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-500" />
            <span>
              <strong className="text-foreground">No deleted losses:</strong> Every settled pick, including losses, draws on 1X2 winner picks, and voided or retired matches, stays in the public ledger on Top Picks, Lines &amp; Totals, and Fan Favourites.
            </span>
          </li>
          <li className="flex items-start gap-2">
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-500" />
            <span>
              <strong className="text-foreground">Automated pre-match line-up checks:</strong> Before kick-off, live availability checks monitor key absences and injuries and can withdraw or downgrade signals when late team news changes match value.
            </span>
          </li>
          <li className="flex items-start gap-2">
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-500" />
            <span>
              <strong className="text-foreground">AI-assisted newsroom with grounded stats:</strong> Daily previews in Match Analysis combine structured team form, head-to-head history, and market movement into readable briefings with canonical URLs and clear risk disclaimers.
            </span>
          </li>
          <li className="flex items-start gap-2">
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-500" />
            <span>
              <strong className="text-foreground">Machine-readable transparency:</strong> PicklyPro publishes public RSS feeds, XML sitemaps, llms.txt documentation, Markdown responses, and a read-only public MCP endpoint so researchers and AI assistants can inspect verified records directly.
            </span>
          </li>
        </ul>
      </section>

      <section className="rounded-xl border border-emerald-500/30 bg-emerald-500/5 p-6 space-y-3">
        <div className="flex items-center gap-2 text-sm font-semibold text-foreground">
          <Sparkles className="h-4 w-4 text-emerald-500" />
          Explore Verified Public Tools
        </div>
        <p className="text-xs leading-relaxed text-muted-foreground sm:text-sm">
          Inspect our public track record before choosing any plan, or contact our team directly at{' '}
          <a href="mailto:support@picklypro.com" className="font-medium text-foreground underline">
            support@picklypro.com
          </a>
          . PicklyPro is strictly for adults 18+ and provides statistical analysis only.
        </p>
        <div className="flex flex-wrap gap-2 pt-1 text-xs">
          <Link href="/top" className="rounded-md border border-border bg-card px-3 py-1.5 font-medium hover:bg-accent transition-colors">
            Top Picks Record
          </Link>
          <Link href="/totals" className="rounded-md border border-border bg-card px-3 py-1.5 font-medium hover:bg-accent transition-colors">
            Lines &amp; Totals
          </Link>
          <Link href="/stats" className="rounded-md border border-border bg-card px-3 py-1.5 font-medium hover:bg-accent transition-colors">
            Public Stats
          </Link>
          <Link href="/how-to-use" className="rounded-md border border-border bg-card px-3 py-1.5 font-medium hover:bg-accent transition-colors">
            How to Use
          </Link>
          <Link href="/contact" className="rounded-md border border-border bg-card px-3 py-1.5 font-medium hover:bg-accent transition-colors">
            Contact Support
          </Link>
          <Link href="/pricing" className="rounded-md border border-emerald-500/40 bg-emerald-500/15 px-3 py-1.5 font-semibold text-emerald-500 hover:bg-emerald-500/25 transition-colors">
            PicklyPro Pass
          </Link>
        </div>
      </section>
    </div>
  )
}
