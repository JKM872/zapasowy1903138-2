import type { Metadata } from 'next'

const TITLE = 'Sports Match Analysis & Previews'
const DESCRIPTION =
  'Free data-driven sports match previews covering team form, H2H history, injuries, probabilities, and market prices across major leagues.'

const BREADCRUMB_JSONLD = {
  '@context': 'https://schema.org',
  '@type': 'BreadcrumbList',
  itemListElement: [
    { '@type': 'ListItem', position: 1, name: 'Home', item: 'https://picklypro.com' },
    { '@type': 'ListItem', position: 2, name: 'Match Analysis', item: 'https://picklypro.com/analysis' },
  ],
}

export const metadata: Metadata = {
  title: TITLE,
  description: DESCRIPTION,
  alternates: { canonical: '/analysis' },
  openGraph: {
    url: '/analysis',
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

export default function AnalysisLayout({ children }: { children: React.ReactNode }) {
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
