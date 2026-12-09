import type { Metadata } from 'next'

const TITLE = 'Lines & Totals: Over/Under, BTTS & 10-Match Hit Tables'
const DESCRIPTION =
  'Over/Under, BTTS, and Sets O/U analytics anchored to balanced Pinnacle and sharp lines with 10-match form and H2H hit-rate tables.'

const BREADCRUMB_JSONLD = {
  '@context': 'https://schema.org',
  '@type': 'BreadcrumbList',
  itemListElement: [
    { '@type': 'ListItem', position: 1, name: 'Home', item: 'https://picklypro.com' },
    { '@type': 'ListItem', position: 2, name: 'Lines & Totals', item: 'https://picklypro.com/totals' },
  ],
}

export const metadata: Metadata = {
  title: TITLE,
  description: DESCRIPTION,
  alternates: { canonical: '/totals' },
  openGraph: {
    url: '/totals',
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

export default function TotalsLayout({ children }: { children: React.ReactNode }) {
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
