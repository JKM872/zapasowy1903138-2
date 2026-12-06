import type { Metadata } from 'next'

const TITLE = 'Lines & Totals: Over/Under, BTTS & 10-Match Hit Tables'
const DESCRIPTION =
  'Over/Under, BTTS, and Sets O/U analytics anchored to balanced Pinnacle and sharp lines with 10-match form and H2H hit-rate tables.'

export const metadata: Metadata = {
  title: TITLE,
  description: DESCRIPTION,
  alternates: { canonical: '/totals' },
  openGraph: {
    url: '/totals',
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

export default function TotalsLayout({ children }: { children: React.ReactNode }) {
  return children
}
