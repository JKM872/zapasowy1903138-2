import type { Metadata } from 'next'

const TITLE = 'Top Picks: Verified Grade A Sports Picks & Public ROI'
const DESCRIPTION =
  'Inspect Pickly Top Picks across Grade A, B, and C with pre-match timestamps, closing line value (CLV), flat-stake bankroll history, and full settled results.'

export const metadata: Metadata = {
  title: TITLE,
  description: DESCRIPTION,
  alternates: { canonical: '/top' },
  openGraph: {
    url: '/top',
    title: `${TITLE} | Pickly`,
    description: DESCRIPTION,
    siteName: 'Pickly',
    type: 'website',
  },
  twitter: {
    card: 'summary_large_image',
    title: `${TITLE} | Pickly`,
    description: DESCRIPTION,
  },
}

export default function TopLayout({ children }: { children: React.ReactNode }) {
  return children
}
