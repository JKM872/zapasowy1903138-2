import type { MetadataRoute } from 'next'
import { SEO_SPORTS, SITE_ORIGIN, getStaticArticles } from '@/lib/staticArticles'
import { BETTING_TOOLS } from '@/lib/bettingTools'
import { SEO_LEAGUES } from '@/lib/seoLeagues'

export const dynamic = 'force-static'

const CORE_ROUTES: Array<{
  path: string
  changeFrequency: MetadataRoute.Sitemap[number]['changeFrequency']
  priority: number
}> = [
  { path: '', changeFrequency: 'hourly', priority: 1.0 },
  { path: '/live', changeFrequency: 'hourly', priority: 0.9 },
  { path: '/top', changeFrequency: 'hourly', priority: 0.9 },
  { path: '/totals', changeFrequency: 'hourly', priority: 0.9 },
  { path: '/dropping-odds', changeFrequency: 'hourly', priority: 0.8 },
  { path: '/fan-favourites', changeFrequency: 'hourly', priority: 0.8 },
  { path: '/analysis', changeFrequency: 'hourly', priority: 0.9 },
  { path: '/pricing', changeFrequency: 'monthly', priority: 0.9 },
  { path: '/vip-mcp', changeFrequency: 'monthly', priority: 0.85 },
  { path: '/compare', changeFrequency: 'monthly', priority: 0.85 },
  { path: '/tools', changeFrequency: 'monthly', priority: 0.85 },
  { path: '/stats', changeFrequency: 'daily', priority: 0.7 },
  { path: '/leaderboard', changeFrequency: 'daily', priority: 0.6 },
  { path: '/about', changeFrequency: 'monthly', priority: 0.7 },
  { path: '/contact', changeFrequency: 'monthly', priority: 0.6 },
  { path: '/how-to-use', changeFrequency: 'monthly', priority: 0.4 },
  { path: '/terms', changeFrequency: 'monthly', priority: 0.2 },
  { path: '/privacy', changeFrequency: 'monthly', priority: 0.2 },
  { path: '/responsible-gambling', changeFrequency: 'monthly', priority: 0.2 },
]

function parseArticleDate(raw?: string): Date {
  if (!raw) return new Date()
  const parsed = new Date(raw)
  return Number.isNaN(parsed.getTime()) ? new Date() : parsed
}

const STATIC_LAST_MOD = new Date('2026-12-27T00:00:00Z')

export default function sitemap(): MetadataRoute.Sitemap {
  const now = new Date()

  const coreEntries: MetadataRoute.Sitemap = CORE_ROUTES.map((route) => ({
    url: `${SITE_ORIGIN}${route.path || '/'}`,
    lastModified: route.changeFrequency === 'monthly' ? STATIC_LAST_MOD : now,
    changeFrequency: route.changeFrequency,
    priority: route.priority,
  }))

  const sportEntries: MetadataRoute.Sitemap = SEO_SPORTS.map((sport) => ({
    url: `${SITE_ORIGIN}/sports/${sport.slug}`,
    lastModified: now,
    changeFrequency: 'daily',
    priority: 0.85,
  }))

  const leagueEntries: MetadataRoute.Sitemap = SEO_LEAGUES.map((league) => ({
    url: `${SITE_ORIGIN}/leagues/${league.slug}`,
    lastModified: now,
    changeFrequency: 'daily',
    priority: 0.85,
  }))

  const toolEntries: MetadataRoute.Sitemap = BETTING_TOOLS.map((tool) => ({
    url: `${SITE_ORIGIN}/tools/${tool.slug}`,
    lastModified: STATIC_LAST_MOD,
    changeFrequency: 'monthly',
    priority: 0.85,
  }))

  const articleEntries: MetadataRoute.Sitemap = getStaticArticles().map((article) => ({
    url: `${SITE_ORIGIN}/analysis/${article.slug}`,
    lastModified: parseArticleDate(article.publishedAt || article.date),
    changeFrequency: 'daily',
    priority: 0.75,
  }))

  return [...coreEntries, ...sportEntries, ...leagueEntries, ...toolEntries, ...articleEntries]
}
