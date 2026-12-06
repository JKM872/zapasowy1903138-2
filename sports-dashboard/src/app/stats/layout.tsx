import type { Metadata } from 'next'

const TITLE = 'Public Sports Picks Stats, ROI & CLV'
const DESCRIPTION =
  'Transparent 30-day and all-time accuracy, ROI, closing line value, and per-sport breakdowns for Pickly analytical picks.'

export const metadata: Metadata = {
  title: TITLE,
  description: DESCRIPTION,
  alternates: { canonical: '/stats' },
  openGraph: {
    url: '/stats',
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

export default function StatsLayout({ children }: { children: React.ReactNode }) {
  return children
}
