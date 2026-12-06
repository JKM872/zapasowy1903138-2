import type { Metadata } from 'next'

const TITLE = 'Dropping Odds & Smart Money Scanner'
const DESCRIPTION =
  'Live scanner tracking sharp odds drops since opening across 9 sports, paired with historical segment ROI ratings and public settled verification.'

export const metadata: Metadata = {
  title: TITLE,
  description: DESCRIPTION,
  alternates: { canonical: '/dropping-odds' },
  openGraph: {
    url: '/dropping-odds',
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

export default function DroppingOddsLayout({ children }: { children: React.ReactNode }) {
  return children
}
