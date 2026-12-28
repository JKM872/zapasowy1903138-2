import type { Metadata } from 'next'

export const metadata: Metadata = {
  title: 'My Picks Tracker',
  description: 'Personal saved picks and settlement tracker on PicklyPro.',
  robots: { index: false, follow: false },
  alternates: { canonical: '/my-bets' },
}

export default function MyBetsLayout({ children }: { children: React.ReactNode }) {
  return children
}
