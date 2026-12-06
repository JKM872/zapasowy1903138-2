import type { Metadata } from 'next'

const TITLE = 'Public Sports Picks Stats, ROI & CLV'
const DESCRIPTION =
  'Transparent 30-day and all-time accuracy, ROI, closing line value, and per-sport breakdowns for PicklyPro analytical picks.'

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
  },
  twitter: {
    card: 'summary_large_image',
    title: `${TITLE} | PicklyPro`,
    description: DESCRIPTION,
  },
}

export default function StatsLayout({ children }: { children: React.ReactNode }) {
  return children
}
