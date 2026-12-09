import type { Metadata } from 'next'

const TITLE = 'Public Sports Picks Stats, ROI & CLV'
const DESCRIPTION =
  'Transparent 30-day and all-time accuracy, ROI, closing line value, and per-sport breakdowns for PicklyPro analytical picks.'

const BREADCRUMB_JSONLD = {
  '@context': 'https://schema.org',
  '@type': 'BreadcrumbList',
  itemListElement: [
    { '@type': 'ListItem', position: 1, name: 'Home', item: 'https://picklypro.com' },
    { '@type': 'ListItem', position: 2, name: 'Public Stats', item: 'https://picklypro.com/stats' },
  ],
}

export const metadata: Metadata = {
  title: TITLE,
  description: DESCRIPTION,
  alternates: { canonical: '/stats' },
  openGraph: {
    url: '/stats',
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

export default function StatsLayout({ children }: { children: React.ReactNode }) {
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
