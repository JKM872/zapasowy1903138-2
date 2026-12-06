import type { MetadataRoute } from 'next'

// Required for `output: 'export'`: generated once at build time as out/sitemap.xml
export const dynamic = 'force-static'

const BASE = 'https://picklypro.com'

const ROUTES: { path: string; freq: 'hourly' | 'daily' | 'monthly'; priority: number }[] = [
  { path: '/', freq: 'hourly', priority: 1 },
  { path: '/top', freq: 'hourly', priority: 0.9 },
  { path: '/totals', freq: 'hourly', priority: 0.9 },
  { path: '/dropping-odds', freq: 'hourly', priority: 0.8 },
  { path: '/fan-favourites', freq: 'hourly', priority: 0.8 },
  { path: '/weekend', freq: 'daily', priority: 0.8 },
  { path: '/analysis', freq: 'hourly', priority: 0.9 },
  { path: '/pricing', freq: 'monthly', priority: 0.9 },
  { path: '/stats', freq: 'daily', priority: 0.7 },
  { path: '/standings', freq: 'daily', priority: 0.7 },
  { path: '/leaderboard', freq: 'daily', priority: 0.6 },
  { path: '/team', freq: 'daily', priority: 0.4 },
  { path: '/how-to-use', freq: 'monthly', priority: 0.4 },
  { path: '/terms', freq: 'monthly', priority: 0.2 },
  { path: '/privacy', freq: 'monthly', priority: 0.2 },
  { path: '/responsible-gambling', freq: 'monthly', priority: 0.2 },
]

export default function sitemap(): MetadataRoute.Sitemap {
  const lastModified = new Date()
  return ROUTES.map((r) => ({
    url: `${BASE}${r.path}`,
    lastModified,
    changeFrequency: r.freq,
    priority: r.priority,
  }))
}
