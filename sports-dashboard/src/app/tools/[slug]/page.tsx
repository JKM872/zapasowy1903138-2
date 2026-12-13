import type { Metadata } from 'next'
import Link from 'next/link'
import { notFound } from 'next/navigation'
import { ArrowLeft, CheckCircle2, Crown, ShieldCheck } from 'lucide-react'
import { BETTING_TOOLS, getBettingTool } from '@/lib/bettingTools'
import { SITE_ORIGIN } from '@/lib/staticArticles'
import { BettingCalculatorClient } from '@/components/tools/BettingCalculatorClient'
import { ArticleProofStrip } from '@/components/analysis/ArticleProofStrip'
import { FreePickNewsletterBox } from '@/components/shared/FreePickNewsletterBox'

export const dynamic = 'force-static'
export const dynamicParams = false

interface ToolPageProps {
  params: Promise<{ slug: string }>
}

export async function generateStaticParams(): Promise<Array<{ slug: string }>> {
  return BETTING_TOOLS.map((tool) => ({ slug: tool.slug }))
}

export async function generateMetadata({ params }: ToolPageProps): Promise<Metadata> {
  const { slug } = await params
  const tool = getBettingTool(slug)
  if (!tool) {
    return { title: 'Betting Calculator', robots: { index: false, follow: false } }
  }
  const canonicalPath = `/tools/${tool.slug}`
  return {
    title: tool.metaTitle,
    description: tool.metaDescription,
    keywords: [...tool.keywords, 'PicklyPro'],
    alternates: { canonical: canonicalPath },
    openGraph: {
      type: 'website',
      url: `${SITE_ORIGIN}${canonicalPath}`,
      title: `${tool.metaTitle} | PicklyPro`,
      description: tool.metaDescription,
      siteName: 'PicklyPro',
      images: [{ url: `${SITE_ORIGIN}/og-image.png`, width: 1200, height: 630, alt: tool.h1 }],
    },
    twitter: {
      card: 'summary_large_image',
      title: `${tool.metaTitle} | PicklyPro`,
      description: tool.metaDescription,
      images: [`${SITE_ORIGIN}/og-image.png`],
    },
  }
}

export default async function BettingToolDetailPage({ params }: ToolPageProps) {
  const { slug } = await params
  const tool = getBettingTool(slug)
  if (!tool) {
    notFound()
  }

  const pageUrl = `${SITE_ORIGIN}/tools/${tool.slug}`
  const schemaGraph = {
    '@context': 'https://schema.org',
    '@graph': [
      {
        '@type': 'WebApplication',
        name: tool.h1,
        url: pageUrl,
        applicationCategory: 'FinanceApplication',
        operatingSystem: 'Any',
        offers: { '@type': 'Offer', price: '0', priceCurrency: 'USD' },
        description: tool.metaDescription,
        publisher: { '@type': 'Organization', name: 'PicklyPro', url: SITE_ORIGIN },
      },
      {
        '@type': 'BreadcrumbList',
        itemListElement: [
          { '@type': 'ListItem', position: 1, name: 'Home', item: SITE_ORIGIN },
          { '@type': 'ListItem', position: 2, name: 'Calculators', item: `${SITE_ORIGIN}/tools` },
          { '@type': 'ListItem', position: 3, name: tool.shortName, item: pageUrl },
        ],
      },
      {
        '@type': 'FAQPage',
        mainEntity: tool.faqs.map((faq) => ({
          '@type': 'Question',
          name: faq.question,
          acceptedAnswer: { '@type': 'Answer', text: faq.answer },
        })),
      },
    ],
  }

  return (
    <div className="mx-auto max-w-4xl space-y-6 px-3 py-6 sm:px-4">
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(schemaGraph) }}
      />

      <nav aria-label="Breadcrumb" className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
        <div className="flex flex-wrap items-center gap-1.5">
          <Link href="/" className="hover:text-foreground transition-colors">Home</Link>
          <span>/</span>
          <Link href="/tools" className="hover:text-foreground transition-colors">Calculators</Link>
          <span>/</span>
          <span className="font-medium text-foreground">{tool.shortName}</span>
        </div>
        <Link
          href="/tools"
          className="inline-flex items-center gap-1.5 rounded-md border border-border px-2.5 py-1 text-xs font-medium text-foreground hover:bg-accent transition-colors"
        >
          <ArrowLeft className="h-3.5 w-3.5" /> All Calculators
        </Link>
      </nav>

      <header className="space-y-2.5">
        <span className="inline-block rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-500">
          {tool.badge}
        </span>
        <h1 className="text-2xl font-bold tracking-tight text-foreground sm:text-3xl">
          {tool.h1}
        </h1>
        <p className="text-sm leading-relaxed text-muted-foreground sm:text-base">
          {tool.intro}
        </p>
      </header>

      <BettingCalculatorClient slug={tool.slug} />

      <ArticleProofStrip />

      <section className="rounded-xl border border-border bg-card p-5 space-y-3">
        <h2 className="text-base font-bold text-foreground">How the Formula Works</h2>
        <p className="text-xs leading-relaxed text-muted-foreground sm:text-sm">
          {tool.formulaSummary}
        </p>
        <ul className="space-y-2 pt-1">
          {tool.useCases.map((item) => (
            <li key={item} className="flex items-start gap-2 text-xs leading-relaxed text-muted-foreground sm:text-sm">
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-500" />
              <span>{item}</span>
            </li>
          ))}
        </ul>
      </section>

      <FreePickNewsletterBox source="web" />

      <section aria-label="Calculator FAQ" className="space-y-3">
        <h2 className="text-lg font-bold text-foreground">Frequently Asked Questions</h2>
        <div className="grid gap-3 sm:grid-cols-3">
          {tool.faqs.map((faq) => (
            <div key={faq.question} className="rounded-xl border border-border bg-card p-4 space-y-1.5">
              <h3 className="text-sm font-semibold text-foreground">{faq.question}</h3>
              <p className="text-xs leading-relaxed text-muted-foreground">{faq.answer}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="rounded-xl border border-border bg-card/70 p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-bold text-foreground">More Free PicklyPro Calculators</h2>
          <Link href="/pricing" className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-500 hover:underline">
            <Crown className="h-3.5 w-3.5" /> Unlock Grade A Picks
          </Link>
        </div>
        <div className="flex flex-wrap gap-2">
          {BETTING_TOOLS.map((other) => (
            <Link
              key={other.slug}
              href={`/tools/${other.slug}`}
              className={
                other.slug === tool.slug
                  ? 'rounded-md border border-emerald-500/40 bg-emerald-500/10 px-3 py-1 text-xs font-semibold text-emerald-500'
                  : 'rounded-md border border-border px-3 py-1 text-xs text-muted-foreground hover:bg-accent hover:text-foreground transition-colors'
              }
            >
              {other.shortName}
            </Link>
          ))}
          <Link href="/top" className="rounded-md border border-border px-3 py-1 text-xs text-muted-foreground hover:bg-accent hover:text-foreground transition-colors">
            Top Picks Record
          </Link>
          <Link href="/compare" className="rounded-md border border-border px-3 py-1 text-xs text-muted-foreground hover:bg-accent hover:text-foreground transition-colors">
            Compare Tools
          </Link>
        </div>
        <p className="flex items-center gap-1.5 text-[11px] text-muted-foreground pt-1">
          <ShieldCheck className="h-3.5 w-3.5 text-emerald-500 shrink-0" />
          Statistical analytics only. PicklyPro is not a bookmaker and does not accept wagers. 18+.
        </p>
      </section>
    </div>
  )
}
