import type { Metadata } from 'next'

const TITLE = 'Sports Match Analysis & Previews'
const DESCRIPTION =
  'Free data-driven sports match previews covering team form, H2H history, injuries, probabilities, and market prices across major leagues.'

export const metadata: Metadata = {
  title: TITLE,
  description: DESCRIPTION,
  alternates: { canonical: '/analysis' },
  openGraph: {
    url: '/analysis',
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

export default function AnalysisLayout({ children }: { children: React.ReactNode }) {
  return children
}
