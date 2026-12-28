import type { Metadata } from 'next'

const TITLE = 'Live Scores, Match Stats & Win Probability'
const DESCRIPTION =
  'Real-time live scores, in-play statistics, confirmed lineups, dynamic win probabilities, and live PicklyPro pick status across 9 sports.'

export const metadata: Metadata = {
  title: TITLE,
  description: DESCRIPTION,
  alternates: { canonical: '/live' },
  openGraph: {
    url: '/live',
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

export default function LiveLayout({ children }: { children: React.ReactNode }) {
  return children
}
