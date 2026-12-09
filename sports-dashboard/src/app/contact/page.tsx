import type { Metadata } from 'next'
import Link from 'next/link'
import { Clock, CreditCard, Globe, Mail, MapPin, ShieldCheck, Terminal } from 'lucide-react'

export const dynamic = 'force-static'

const TITLE = 'Contact PicklyPro Support & Media Inquiries'
const DESCRIPTION =
  'Reach PicklyPro support for subscription help, billing, data corrections, press, or API and MCP inquiries. Direct email support at support@picklypro.com.'

export const metadata: Metadata = {
  title: TITLE,
  description: DESCRIPTION,
  alternates: { canonical: '/contact' },
  openGraph: {
    url: '/contact',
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

const CONTACT_SCHEMA = {
  '@context': 'https://schema.org',
  '@graph': [
    {
      '@type': 'ContactPage',
      '@id': 'https://picklypro.com/contact#page',
      url: 'https://picklypro.com/contact',
      name: TITLE,
      description: DESCRIPTION,
      isPartOf: { '@id': 'https://picklypro.com/#website' },
      mainEntity: { '@id': 'https://picklypro.com/#organization' },
    },
    {
      '@type': 'BreadcrumbList',
      itemListElement: [
        { '@type': 'ListItem', position: 1, name: 'Home', item: 'https://picklypro.com' },
        { '@type': 'ListItem', position: 2, name: 'Contact', item: 'https://picklypro.com/contact' },
      ],
    },
  ],
}

export default function ContactPage() {
  return (
    <div className="mx-auto max-w-4xl space-y-8 px-3 py-8 sm:px-4">
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(CONTACT_SCHEMA) }}
      />

      <header className="space-y-3">
        <p className="text-xs font-semibold uppercase tracking-wider text-emerald-500">
          Direct Support &amp; Inquiries
        </p>
        <h1 className="text-2xl font-bold tracking-tight sm:text-4xl">
          Contact PicklyPro
        </h1>
        <p className="text-sm leading-relaxed text-muted-foreground sm:text-base">
          Have a question about PicklyPro Pass subscriptions, data verification, match settlement corrections, media partnerships, or public MCP integration? Reach our team directly using the channels below.
        </p>
      </header>

      <section className="grid gap-4 sm:grid-cols-2">
        <div className="rounded-xl border border-border bg-card p-5 space-y-2.5">
          <div className="flex items-center gap-2 text-sm font-semibold text-foreground">
            <Mail className="h-4 w-4 text-emerald-500" />
            Email Support
          </div>
          <p className="text-xs leading-relaxed text-muted-foreground sm:text-sm">
            For account help, billing questions, bug reports, or editorial feedback, write directly to:
          </p>
          <a
            href="mailto:support@picklypro.com"
            className="inline-flex items-center gap-1.5 text-sm font-semibold text-emerald-500 hover:underline"
          >
            support@picklypro.com
          </a>
          <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
            <Clock className="h-3.5 w-3.5 shrink-0" />
            Typical response time: within 24 hours on business days (English &amp; Polish).
          </p>
        </div>

        <div className="rounded-xl border border-border bg-card p-5 space-y-2.5">
          <div className="flex items-center gap-2 text-sm font-semibold text-foreground">
            <CreditCard className="h-4 w-4 text-emerald-500" />
            Billing &amp; 1-Click Cancellation
          </div>
          <p className="text-xs leading-relaxed text-muted-foreground sm:text-sm">
            PicklyPro Pass members can switch plans, download invoices, or cancel anytime in 1 click directly from the self-service Billing Portal on the Pricing page without waiting for email support.
          </p>
          <Link
            href="/pricing"
            className="inline-flex items-center rounded-md border border-border px-3 py-1.5 text-xs font-medium text-foreground hover:bg-accent transition-colors"
          >
            Open Pricing &amp; Billing Portal
          </Link>
        </div>

        <div className="rounded-xl border border-border bg-card p-5 space-y-2.5">
          <div className="flex items-center gap-2 text-sm font-semibold text-foreground">
            <Terminal className="h-4 w-4 text-emerald-500" />
            Developers, AI Agents &amp; Press
          </div>
          <p className="text-xs leading-relaxed text-muted-foreground sm:text-sm">
            PicklyPro provides public read-only documentation and machine-readable endpoints for researchers, journalists, and AI assistants:
          </p>
          <ul className="space-y-1 text-xs text-muted-foreground">
            <li>
              Public MCP Server:{' '}
              <a href="https://picklypro.com/mcp" className="font-mono text-foreground underline">
                https://picklypro.com/mcp
              </a>
            </li>
            <li>
              LLMs Reference:{' '}
              <a href="https://picklypro.com/llms.txt" className="font-mono text-foreground underline">
                https://picklypro.com/llms.txt
              </a>
            </li>
            <li>
              OpenAPI Spec:{' '}
              <a href="https://picklypro.com/openapi.json" className="font-mono text-foreground underline">
                https://picklypro.com/openapi.json
              </a>
            </li>
          </ul>
        </div>

        <div className="rounded-xl border border-border bg-card p-5 space-y-2.5">
          <div className="flex items-center gap-2 text-sm font-semibold text-foreground">
            <MapPin className="h-4 w-4 text-emerald-500" />
            Operating Region &amp; Coverage
          </div>
          <p className="text-xs leading-relaxed text-muted-foreground sm:text-sm">
            PicklyPro operates from Lodz, Poland (European Union) and serves sports analytics users globally across Europe, the United Kingdom, the Americas, and Asia.
          </p>
          <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
            <Globe className="h-3.5 w-3.5 shrink-0" />
            Canonical domain: https://picklypro.com
          </p>
        </div>
      </section>

      <section className="rounded-xl border border-border/80 bg-muted/30 p-5 space-y-2 text-xs text-muted-foreground">
        <div className="flex items-center gap-2 text-sm font-semibold text-foreground">
          <ShieldCheck className="h-4 w-4 text-emerald-500" />
          Responsible Gambling &amp; Legal Resources
        </div>
        <p className="leading-relaxed">
          PicklyPro is an independent statistical analytics service and is not a bookmaker. We cannot process wagers, settle sportsbook tickets, or resolve bookmaker account disputes. If you or someone you know needs support for gambling-related harm, please review our{' '}
          <Link href="/responsible-gambling" className="text-foreground underline">
            Responsible Gambling guide
          </Link>
          ,{' '}
          <Link href="/terms" className="text-foreground underline">
            Terms of Service
          </Link>
          , and{' '}
          <Link href="/privacy" className="text-foreground underline">
            Privacy Policy
          </Link>
          .
        </p>
      </section>
    </div>
  )
}
