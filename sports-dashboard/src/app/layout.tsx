import type { Metadata, Viewport } from 'next'
import { Instrument_Sans, Red_Hat_Display, Red_Hat_Mono } from 'next/font/google'
import './globals.css'
import { Providers } from '@/components/providers'
import { AppShell } from '@/components/layout/AppShell'
import { Toaster } from '@/components/ui/sonner'

const instrumentSans = Instrument_Sans({
  variable: '--font-sans',
  subsets: ['latin'],
  weight: ['400', '500', '600', '700'],
})

const redHatDisplay = Red_Hat_Display({
  variable: '--font-display',
  subsets: ['latin'],
  weight: ['600', '700', '800'],
})

const redHatMono = Red_Hat_Mono({
  variable: '--font-mono',
  subsets: ['latin'],
  weight: ['400', '500', '600', '700'],
})



const SITE_URL = 'https://picklypro.com'
const SITE_TITLE = 'PicklyPro: Verified Sports Picks, Odds & Public Results'
const SITE_DESCRIPTION =
  'PicklyPro delivers verified sports picks, live dropping odds, Over/Under hit tables, and public ROI and CLV across 9 sports. Analytics only, not a bookmaker.'

const STRUCTURED_DATA = {
  '@context': 'https://schema.org',
  '@graph': [
    {
      '@type': 'Organization',
      '@id': `${SITE_URL}/#organization`,
      name: 'PicklyPro',
      alternateName: ['PicklyPro Sports', 'Pickly Pro'],
      url: SITE_URL,
      description: SITE_DESCRIPTION,
      logo: {
        '@type': 'ImageObject',
        url: `${SITE_URL}/pickly-icon-512.png`,
        width: 512,
        height: 512,
      },
      email: 'support@picklypro.com',
      contactPoint: {
        '@type': 'ContactPoint',
        contactType: 'customer support',
        email: 'support@picklypro.com',
        url: `${SITE_URL}/contact`,
        availableLanguage: ['English', 'Polish'],
      },
      address: {
        '@type': 'PostalAddress',
        addressLocality: 'Lodz',
        addressRegion: 'Lodzkie',
        addressCountry: 'PL',
      },
      knowsAbout: [
        'Sports Betting Analytics',
        'Closing Line Value (CLV)',
        'Dropping Odds Detection',
        'Over/Under Probability Modeling',
        'Expected Value (+EV) Sports Picks',
        'Verified Sports Prediction Ledger',
        'Football Predictions',
        'NBA Basketball Analytics',
        'Tennis Match Analytics',
        'Ice Hockey Analytics',
      ],
      publishingPrinciples: `${SITE_URL}/how-to-use`,
    },
    {
      '@type': 'WebSite',
      '@id': `${SITE_URL}/#website`,
      name: 'PicklyPro',
      alternateName: 'PicklyPro Sports Analytics',
      url: SITE_URL,
      publisher: { '@id': `${SITE_URL}/#organization` },
      inLanguage: 'en',
    },
    {
      '@type': 'WebApplication',
      '@id': `${SITE_URL}/#app`,
      name: 'PicklyPro',
      applicationCategory: 'SportsApplication',
      operatingSystem: 'Web',
      url: SITE_URL,
      description: SITE_DESCRIPTION,
      publisher: { '@id': `${SITE_URL}/#organization` },
      offers: [
        {
          '@type': 'Offer',
          name: 'Free Plan',
          price: '0',
          priceCurrency: 'USD',
        },
        {
          '@type': 'Offer',
          name: 'PicklyPro Weekly Pass',
          price: '6.99',
          priceCurrency: 'USD',
        },
        {
          '@type': 'Offer',
          name: 'PicklyPro Monthly Pass',
          price: '19.99',
          priceCurrency: 'USD',
        },
        {
          '@type': 'Offer',
          name: 'PicklyPro Quarterly Pass',
          price: '44.99',
          priceCurrency: 'USD',
        },
      ],
    },
  ],
}

export const viewport: Viewport = {
  themeColor: [
    { media: '(prefers-color-scheme: dark)', color: '#0B1120' },
    { media: '(prefers-color-scheme: light)', color: '#1D4ED8' },
  ],
}

export const metadata: Metadata = {
  metadataBase: new URL(SITE_URL),
  title: {
    default: SITE_TITLE,
    template: '%s | PicklyPro',
  },
  description: SITE_DESCRIPTION,
  applicationName: 'PicklyPro',
  verification: {
    yandex: 'a2b794fc0f31a978',
  },
  alternates: {
    canonical: '/',
    types: {
      'application/rss+xml': 'https://picklypro.com/feed.xml',
    },
  },
  manifest: '/manifest.webmanifest',
  icons: {
    icon: [
      { url: '/icon.svg', type: 'image/svg+xml' },
      { url: '/favicon.ico', sizes: 'any' },
      { url: '/pickly-icon-192.png', sizes: '192x192', type: 'image/png' },
    ],
    apple: [{ url: '/apple-touch-icon.png', sizes: '180x180', type: 'image/png' }],
  },
  keywords: [
    'PicklyPro',
    'PicklyPro Pass',
    'picklypro.com',
    'sports picks with public results',
    'verified sports picks',
    'sports analytics',
    'dropping odds scanner',
    'smart money odds',
    'over under lines stats',
    'BTTS predictions',
    'closing line value CLV',
    'football predictions',
    'NBA picks',
    'tennis picks',
    'NHL picks',
  ],
  openGraph: {
    type: 'website',
    siteName: 'PicklyPro',
    url: SITE_URL,
    title: SITE_TITLE,
    description: SITE_DESCRIPTION,
    locale: 'en_GB',
    images: [{ url: '/og-image.png', width: 1200, height: 630, alt: SITE_TITLE }],
  },
  twitter: {
    card: 'summary_large_image',
    title: SITE_TITLE,
    description: SITE_DESCRIPTION,
    images: ['/og-image.png'],
  },
  robots: {
    index: true,
    follow: true,
    googleBot: {
      index: true,
      follow: true,
      'max-image-preview': 'large',
      'max-snippet': -1,
      'max-video-preview': -1,
    },
  },
}

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" className="dark" suppressHydrationWarning>
      <body
        className={`${instrumentSans.variable} ${redHatDisplay.variable} ${redHatMono.variable} antialiased`}
        suppressHydrationWarning
      >
        <Providers>
          <AppShell>{children}</AppShell>
          <Toaster richColors position="bottom-right" />
        </Providers>
        <script
          type="application/ld+json"
          dangerouslySetInnerHTML={{ __html: JSON.stringify(STRUCTURED_DATA) }}
        />
      </body>
    </html>
  )
}
