import type { Metadata } from 'next'

const TITLE = 'Top Picks: Verified Grade A Sports Picks & Public ROI'
const DESCRIPTION =
  'Inspect PicklyPro Top Picks across Grade A, B, and C with pre-match timestamps, closing line value (CLV), flat-stake bankroll history, and full settled results.'

const BREADCRUMB_JSONLD = {
  '@context': 'https://schema.org',
  '@type': 'BreadcrumbList',
  itemListElement: [
    { '@type': 'ListItem', position: 1, name: 'Home', item: 'https://picklypro.com' },
    { '@type': 'ListItem', position: 2, name: 'Top Picks', item: 'https://picklypro.com/top' },
  ],
}

export const metadata: Metadata = {
  title: TITLE,
  description: DESCRIPTION,
  alternates: { canonical: '/top' },
  openGraph: {
    url: '/top',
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

export default function TopLayout({ children }: { children: React.ReactNode }) {
  return (
    <>
      {children}
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(BREADCRUMB_JSONLD) }}
      />
    </>
  )
}
