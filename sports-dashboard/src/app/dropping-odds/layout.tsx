import type { Metadata } from 'next'

const TITLE = 'Dropping Odds & Smart Money Scanner'
const DESCRIPTION =
  'Live scanner tracking sharp odds drops since opening across 9 sports, paired with historical segment ROI ratings and public settled verification.'

const BREADCRUMB_JSONLD = {
  '@context': 'https://schema.org',
  '@type': 'BreadcrumbList',
  itemListElement: [
    { '@type': 'ListItem', position: 1, name: 'Home', item: 'https://picklypro.com' },
    { '@type': 'ListItem', position: 2, name: 'Dropping Odds', item: 'https://picklypro.com/dropping-odds' },
  ],
}

export const metadata: Metadata = {
  title: TITLE,
  description: DESCRIPTION,
  alternates: { canonical: '/dropping-odds' },
  openGraph: {
    url: '/dropping-odds',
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

export default function DroppingOddsLayout({ children }: { children: React.ReactNode }) {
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
