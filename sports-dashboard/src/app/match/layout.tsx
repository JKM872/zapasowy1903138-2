import type { Metadata } from 'next'

const TITLE = 'Match Details & Live Stats'
const DESCRIPTION =
  'Full match analysis, live shots and statistics, lineups, dynamic win probability, standings tables, H2H, and team history.'

export const metadata: Metadata = {
  title: TITLE,
  description: DESCRIPTION,
  robots: { index: false, follow: false },
  alternates: { canonical: '/match' },
  openGraph: {
    url: '/match',
    title: `${TITLE} | PicklyPro`,
    description: DESCRIPTION,
    siteName: 'PicklyPro',
    type: 'website',
  },
}

export default function MatchLayout({ children }: { children: React.ReactNode }) {
  return children
}
