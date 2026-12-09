import type { Metadata } from 'next'

const TITLE = 'PicklyPro Pass Pricing: Grade A Sports Analytics Plans'
const DESCRIPTION =
  'Unlock PicklyPro Pass with Grade A picks, 10-match Over/Under hit tables, live Smart Money dropping odds, and full AI reasoning from $6.99/week.'

const PRICING_FAQ_JSONLD = {
  '@context': 'https://schema.org',
  '@type': 'FAQPage',
  mainEntity: [
    {
      '@type': 'Question',
      name: 'Can I cancel right after trying it for a week or month?',
      acceptedAnswer: {
        '@type': 'Answer',
        text: 'Yes. Every subscription includes 1-click self-service cancellation inside the Billing Portal right from this page. No emails, no retention hoops, and you keep full Pro access until the end of your paid period.',
      },
    },
    {
      '@type': 'Question',
      name: 'How do I know the Grade A record is real before paying?',
      acceptedAnswer: {
        '@type': 'Answer',
        text: 'Every single Grade A pick is timestamped before kick-off and stays permanently on our public Top Picks page with its opening odds, sharp closing line (CLV), and official settlement, including wins, losses, and withdrawals.',
      },
    },
    {
      '@type': 'Question',
      name: 'What unlocks immediately after payment?',
      acceptedAnswer: {
        '@type': 'Answer',
        text: 'Within seconds of completing checkout, your account unlocks all live Grade A picks on Top Picks and Lines & Totals, full 10-match and H2H line-coverage tables, live Smart Money Dropping Odds alerts, full AI Decision Manager reasoning, and the Weekend Slip.',
      },
    },
    {
      '@type': 'Question',
      name: 'Why a 3-Month Season Pass instead of a 12-month lock-in?',
      acceptedAnswer: {
        '@type': 'Answer',
        text: 'Sports seasons run in sharp 90-day bursts such as Champions League knockouts, NBA/NHL playoffs, and Grand Slam swings. A 3-month pass gives you 50% off weekly pricing ($0.50/day) without locking you into a full year.',
      },
    },
    {
      '@type': 'Question',
      name: 'Is PicklyPro available in Europe and Asia?',
      acceptedAnswer: {
        '@type': 'Answer',
        text: 'Yes. PicklyPro covers 9 sports across Europe, Asia, the UK, and the Americas, automatically converts all kickoff times into your local browser timezone, supports all 5 global odds formats (DEC, HK, MY, UK, US), and checkout accepts cards, Apple Pay, Google Pay, Link, Revolut Pay, Klarna, BLIK and local payment methods across 135+ currencies.',
      },
    },
  ],
}

export const metadata: Metadata = {
  title: TITLE,
  description: DESCRIPTION,
  alternates: { canonical: '/pricing' },
  openGraph: {
    url: '/pricing',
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

export default function PricingLayout({ children }: { children: React.ReactNode }) {
  return (
    <>
      {children}
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(PRICING_FAQ_JSONLD) }}
      />
    </>
  )
}
