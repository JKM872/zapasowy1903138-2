import type { Metadata } from 'next'

const TITLE = 'League Standings & Tables Across 9 Sports'
const DESCRIPTION =
  'Live league tables, points, form, and standings across Football, Basketball, Ice Hockey, Baseball, Handball, Volleyball, Rugby, Tennis, and MMA.'

export const metadata: Metadata = {
  title: TITLE,
  description: DESCRIPTION,
  robots: { index: false, follow: false },
  alternates: { canonical: '/standings' },
  openGraph: {
    url: '/standings',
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

export default function StandingsLayout({ children }: { children: React.ReactNode }) {
  return children
}
