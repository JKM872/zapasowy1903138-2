import type { Metadata } from 'next'
import Link from 'next/link'
import { ArrowRight, Check, Crown, Minus, ShieldCheck } from 'lucide-react'
import { ArticleProofStrip } from '@/components/analysis/ArticleProofStrip'
import { FreePickNewsletterBox } from '@/components/shared/FreePickNewsletterBox'

export const dynamic = 'force-static'

const TITLE = 'PicklyPro vs Pikkit, Action Network & Oddspedia (2026)'
const DESCRIPTION =
  'Compare PicklyPro Pass pricing, public pre-match verified Grade A ROI, Pinnacle Over/Under tables, and dropping odds against Pikkit, Action Network, and Oddspedia.'

export const metadata: Metadata = {
  title: TITLE,
  description: DESCRIPTION,
  alternates: { canonical: '/compare' },
  openGraph: {
    url: '/compare',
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

const COMPARE_ROWS = [
  {
    criterion: 'Primary Focus',
    picklypro: 'Audited quantitative picks, sharp O/U tables & Smart Money drops',
    pikkit: 'Sportsbook bet-sync & personal bet tracking',
    action: 'US sports media, editorial picks & public betting splits',
    oddspedia: 'Global odds directory & community tipsters',
  },
  {
    criterion: 'Starting Paid Price',
    picklypro: '$6.99/week, $19.99/mo, or $44.99/3 mo ($3.46/wk)',
    pikkit: 'Pikkit Pro monthly / annual tiers (bet sync + line shopping)',
    action: 'Action PRO monthly / annual subscription',
    oddspedia: 'Free ad-supported directory (no unified Pro model ledger)',
  },
  {
    criterion: 'Public Pre-Match Timestamped ROI & CLV',
    picklypro: 'Yes: every pick logged before kick-off with flat 1u ROI & CLV',
    pikkit: 'Tracks your own synced bets, not a central audited model ledger',
    action: 'Individual writer records, mixed formats',
    oddspedia: 'Community user tipster leaderboards',
  },
  {
    criterion: 'Pinnacle-Anchored 10-Match O/U & BTTS Tables',
    picklypro: 'Yes: match-by-match form + H2H line coverage tables',
    pikkit: 'Not included',
    action: 'Limited to selected US props & games',
    oddspedia: 'Basic odds comparison without 10-match line-cover matrices',
  },
  {
    criterion: 'Smart Money Dropping Odds Backtest',
    picklypro: 'Yes: live drops rated by historical segment ROI',
    pikkit: 'Line shopping focus',
    action: 'Sharp money indicators on US leagues',
    oddspedia: 'Raw dropping odds feed without ROI backtest verdicts',
  },
  {
    criterion: 'Global 9-Sport Coverage (EU, Asia & US)',
    picklypro: 'Football, Basketball, Tennis, Hockey, Baseball, Volleyball, Handball, Rugby, MMA',
    pikkit: 'Primarily US legal sportsbooks',
    action: 'Primarily US major leagues (NFL, NBA, MLB, NHL)',
    oddspedia: 'Global multi-sport odds directory',
  },
  {
    criterion: 'Cancel Anytime / No 12-Month Lock-In',
    picklypro: 'Yes: 1-click self-service cancellation in Billing Portal',
    pikkit: 'Monthly or annual plans',
    action: 'Monthly or annual plans',
    oddspedia: 'Free tier',
  },
  {
    criterion: 'Public MCP & Markdown Access for AI Agents',
    picklypro: 'Yes: live no-auth /mcp server + Accept: text/markdown',
    pikkit: 'Not offered',
    action: 'Not offered',
    oddspedia: 'Not offered',
  },
]

const COMPARE_FAQS = [
  {
    question: 'How much does PicklyPro Pass cost compared to Pikkit Pro or Action Network PRO?',
    answer:
      'PicklyPro Pass starts at $6.99 per week with zero annual lock-in, $19.99 per month, or $44.99 for a 3-month Season Pass ($3.46 per week equivalent). You can test a single week and cancel in 1 click directly from the Billing Portal.',
  },
  {
    question: 'Can I use PicklyPro alongside a bet tracker like Pikkit?',
    answer:
      'Yes. Pikkit focuses on automatically syncing your personal sportsbook slips after you place them, while PicklyPro helps you find data-backed pre-match edges, sharp Over/Under coverage tables, and Smart Money dropping odds before kick-off.',
  },
  {
    question: 'How does PicklyPro prove its Grade A record is genuine?',
    answer:
      'Every Grade A pick is timestamped in automated logs before kick-off and becomes 100% public after settlement on the Top Picks page, displaying opening odds, sharp closing line value (CLV), wins, losses, draws, and withdrawals.',
  },
  {
    question: 'Is PicklyPro a sportsbook or gambling operator?',
    answer:
      'No. PicklyPro is an independent statistical analytics and market-data platform. We do not accept bets, hold player funds, or earn affiliate revenue from losing wagers. Adults 18+ only.',
  },
]

const COMPARE_SCHEMA = {
  '@context': 'https://schema.org',
  '@graph': [
    {
      '@type': 'WebPage',
      '@id': 'https://picklypro.com/compare#page',
      url: 'https://picklypro.com/compare',
      name: TITLE,
      description: DESCRIPTION,
      isPartOf: { '@id': 'https://picklypro.com/#website' },
    },
    {
      '@type': 'BreadcrumbList',
      itemListElement: [
        { '@type': 'ListItem', position: 1, name: 'Home', item: 'https://picklypro.com' },
        { '@type': 'ListItem', position: 2, name: 'Compare Sports Analytics Tools', item: 'https://picklypro.com/compare' },
      ],
    },
    {
      '@type': 'FAQPage',
      mainEntity: COMPARE_FAQS.map((item) => ({
        '@type': 'Question',
        name: item.question,
        acceptedAnswer: {
          '@type': 'Answer',
          text: item.answer,
        },
      })),
    },
  ],
}

export default function ComparePage() {
  return (
    <div className="mx-auto max-w-6xl space-y-8 px-3 py-8 sm:px-4">
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(COMPARE_SCHEMA) }}
      />

      <header className="space-y-3">
        <p className="text-xs font-semibold uppercase tracking-wider text-emerald-500">
          Sports Analytics Comparison Guide
        </p>
        <h1 className="text-2xl font-bold tracking-tight sm:text-4xl">
          PicklyPro vs Pikkit, Action Network &amp; Oddspedia
        </h1>
        <p className="max-w-3xl text-sm leading-relaxed text-muted-foreground sm:text-base">
          Choosing a sports analytics tool depends on what you need before kick-off. Below is an objective side-by-side breakdown comparing PicklyPro against Pikkit, Action Network, and Oddspedia across pricing, public ROI verification, Over/Under statistical tables, dropping odds backtests, and global league coverage.
        </p>
      </header>

      <ArticleProofStrip />

      <section aria-label="Feature comparison table" className="space-y-3">
        <h2 className="text-lg font-bold tracking-tight text-foreground sm:text-xl">
          Side-by-Side Feature &amp; Pricing Comparison
        </h2>
        <div className="overflow-x-auto rounded-xl border border-border bg-card">
          <table className="w-full min-w-[720px] text-left text-xs sm:text-sm">
            <thead>
              <tr className="border-b border-border bg-muted/40 text-[11px] uppercase tracking-wide text-muted-foreground">
                <th className="px-4 py-3 font-semibold">Feature</th>
                <th className="px-4 py-3 font-semibold text-emerald-500">PicklyPro</th>
                <th className="px-4 py-3 font-semibold">Pikkit</th>
                <th className="px-4 py-3 font-semibold">Action Network</th>
                <th className="px-4 py-3 font-semibold">Oddspedia</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border/60">
              {COMPARE_ROWS.map((row) => (
                <tr key={row.criterion} className="align-top hover:bg-muted/20 transition-colors">
                  <td className="px-4 py-3 font-semibold text-foreground">{row.criterion}</td>
                  <td className="px-4 py-3 font-medium text-foreground bg-emerald-500/[0.04]">
                    <span className="inline-flex items-start gap-1.5">
                      <Check className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-500" />
                      <span>{row.picklypro}</span>
                    </span>
                  </td>
                  <td className="px-4 py-3 text-muted-foreground">{row.pikkit}</td>
                  <td className="px-4 py-3 text-muted-foreground">{row.action}</td>
                  <td className="px-4 py-3 text-muted-foreground">{row.oddspedia}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section aria-label="Which tool fits your workflow" className="space-y-3">
        <h2 className="text-lg font-bold tracking-tight text-foreground sm:text-xl">
          Which Platform Fits Your Workflow?
        </h2>
        <div className="grid gap-4 md:grid-cols-2">
          <div className="rounded-xl border border-emerald-500/35 bg-card p-5 space-y-2">
            <h3 className="flex items-center gap-2 text-sm font-bold text-foreground">
              <Crown className="h-4 w-4 text-amber-500" />
              Choose PicklyPro if you want audited pre-match edges
            </h3>
            <p className="text-xs leading-relaxed text-muted-foreground sm:text-sm">
              PicklyPro is built for bettors and analysts who want verifiable numbers before placing a pick: pre-match timestamped Grade A selections, Pinnacle-anchored 10-match Over/Under and BTTS hit tables, historically backtested Smart Money dropping odds, and full European, Asian, and US coverage starting at $6.99 per week with 1-click cancellation.
            </p>
          </div>

          <div className="rounded-xl border border-border bg-card p-5 space-y-2">
            <h3 className="flex items-center gap-2 text-sm font-bold text-foreground">
              <Minus className="h-4 w-4 text-muted-foreground" />
              When Pikkit, Action Network, or Oddspedia make sense
            </h3>
            <p className="text-xs leading-relaxed text-muted-foreground sm:text-sm">
              Pikkit excels if your main goal is automatically syncing personal bet slips from US sportsbooks into a mobile tracker. Action Network focuses on US sports media, podcasts, and editorial consensus. Oddspedia is a broad ad-supported directory for browsing odds across bookmakers. Many disciplined users pair a free odds directory or slip tracker with PicklyPro for verified quantitative selection and CLV tracking.
            </p>
          </div>
        </div>
      </section>

      <section aria-label="Comparison FAQ" className="space-y-3">
        <h2 className="text-lg font-bold tracking-tight text-foreground sm:text-xl">
          Frequently Asked Questions
        </h2>
        <div className="grid gap-4 md:grid-cols-2">
          {COMPARE_FAQS.map((faq) => (
            <div key={faq.question} className="rounded-xl border border-border bg-card p-4 space-y-1.5">
              <h3 className="text-sm font-semibold text-foreground">{faq.question}</h3>
              <p className="text-xs leading-relaxed text-muted-foreground">{faq.answer}</p>
            </div>
          ))}
        </div>
      </section>

      <FreePickNewsletterBox source="compare" />

      <section className="rounded-xl border border-border/80 bg-muted/30 p-5 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="space-y-1">
          <p className="flex items-center gap-1.5 text-sm font-semibold text-foreground">
            <ShieldCheck className="h-4 w-4 text-emerald-500" />
            Inspect the public record before subscribing
          </p>
          <p className="text-xs text-muted-foreground">
            Every settled Grade A, B, and C pick stays permanently visible. Analytics only, not a bookmaker. 18+.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link
            href="/top"
            className="inline-flex items-center gap-1 rounded-lg border border-border bg-card px-3 py-2 text-xs font-medium text-foreground hover:bg-accent transition-colors"
          >
            View Top Picks Record <ArrowRight className="h-3.5 w-3.5" />
          </Link>
          <Link
            href="/pricing"
            className="inline-flex items-center gap-1.5 rounded-lg bg-amber-500 px-3.5 py-2 text-xs font-semibold text-black hover:bg-amber-400 transition-colors"
          >
            <Crown className="h-3.5 w-3.5" /> Try PicklyPro Pass
          </Link>
        </div>
      </section>
    </div>
  )
}
