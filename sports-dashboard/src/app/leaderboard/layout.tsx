import type { Metadata } from 'next'

const TITLE = 'Sports Prediction Models & Accuracy Leaderboard'
const DESCRIPTION =
  'Compare historical hit rates, coverage, and ROI across statistical prediction sources tracked by PicklyPro.'

export const metadata: Metadata = {
  title: TITLE,
  description: DESCRIPTION,
  alternates: { canonical: '/leaderboard' },
  openGraph: {
    url: '/leaderboard',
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

export default function LeaderboardLayout({ children }: { children: React.ReactNode }) {
  return children
}
