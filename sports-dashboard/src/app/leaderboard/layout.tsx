import type { Metadata } from 'next'

const TITLE = 'Sports Prediction Models & Accuracy Leaderboard'
const DESCRIPTION =
  'Compare historical hit rates, coverage, and ROI across statistical prediction sources tracked by Pickly.'

export const metadata: Metadata = {
  title: TITLE,
  description: DESCRIPTION,
  alternates: { canonical: '/leaderboard' },
  openGraph: {
    url: '/leaderboard',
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

export default function LeaderboardLayout({ children }: { children: React.ReactNode }) {
  return children
}
