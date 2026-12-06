import type { Metadata } from 'next'

const TITLE = 'Fan Favourites: Crowd-Backed Sports Picks & ROI'
const DESCRIPTION =
  'Matches where Fan Vote strongly backs one outcome above our minimum odds limits, tracked with full public ROI and settled results.'

export const metadata: Metadata = {
  title: TITLE,
  description: DESCRIPTION,
  alternates: { canonical: '/fan-favourites' },
  openGraph: {
    url: '/fan-favourites',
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

export default function FanFavouritesLayout({ children }: { children: React.ReactNode }) {
  return children
}
