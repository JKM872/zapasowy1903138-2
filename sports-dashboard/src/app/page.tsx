import type { Metadata } from 'next'
import { HomeClient } from './HomeClient'

export const metadata: Metadata = {
  alternates: {
    canonical: '/',
    types: {
      'application/rss+xml': 'https://picklypro.com/feed.xml',
    },
  },
}

export default function HomePage() {
  return <HomeClient />
}
