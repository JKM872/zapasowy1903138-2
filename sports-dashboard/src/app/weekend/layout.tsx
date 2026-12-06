import type { Metadata } from 'next'

const TITLE = 'Weekend Slip: Multi-Leg Sports Picks & Odds'
const DESCRIPTION =
  'Up to three Friday to Sunday multi-leg accumulators combining the strongest Top Picks and Fan Favourites with pre-kick-off lineup and price checks.'

export const metadata: Metadata = {
  title: TITLE,
  description: DESCRIPTION,
  alternates: { canonical: '/weekend' },
  openGraph: {
    url: '/weekend',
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

export default function WeekendLayout({ children }: { children: React.ReactNode }) {
  return children
}
