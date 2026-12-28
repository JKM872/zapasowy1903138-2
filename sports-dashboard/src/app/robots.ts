import type { MetadataRoute } from 'next'

// Required for `output: 'export'`: generated once at build time as out/robots.txt
export const dynamic = 'force-static'

const PUBLIC_ALLOW = '/'
const PRIVATE_DISALLOW = [
  '/my-bets',
  '/vip-mcp/authorize',
  '/team?',
  '/match?',
  '/analysis?',
  '/pricing?',
]

export default function robots(): MetadataRoute.Robots {
  return {
    rules: [
      { userAgent: 'Googlebot', allow: PUBLIC_ALLOW, disallow: PRIVATE_DISALLOW },
      { userAgent: 'Bingbot', allow: PUBLIC_ALLOW, disallow: PRIVATE_DISALLOW },
      { userAgent: 'OAI-SearchBot', allow: PUBLIC_ALLOW, disallow: PRIVATE_DISALLOW },
      { userAgent: 'ChatGPT-User', allow: PUBLIC_ALLOW, disallow: PRIVATE_DISALLOW },
      { userAgent: 'GPTBot', allow: PUBLIC_ALLOW, disallow: PRIVATE_DISALLOW },
      { userAgent: 'PerplexityBot', allow: PUBLIC_ALLOW, disallow: PRIVATE_DISALLOW },
      { userAgent: 'Perplexity-User', allow: PUBLIC_ALLOW, disallow: PRIVATE_DISALLOW },
      { userAgent: 'ClaudeBot', allow: PUBLIC_ALLOW, disallow: PRIVATE_DISALLOW },
      { userAgent: 'Claude-SearchBot', allow: PUBLIC_ALLOW, disallow: PRIVATE_DISALLOW },
      { userAgent: 'Claude-User', allow: PUBLIC_ALLOW, disallow: PRIVATE_DISALLOW },
      { userAgent: 'Google-Extended', allow: PUBLIC_ALLOW, disallow: PRIVATE_DISALLOW },
      { userAgent: 'Applebot', allow: PUBLIC_ALLOW, disallow: PRIVATE_DISALLOW },
      { userAgent: 'Applebot-Extended', allow: PUBLIC_ALLOW, disallow: PRIVATE_DISALLOW },
      { userAgent: 'DuckAssistBot', allow: PUBLIC_ALLOW, disallow: PRIVATE_DISALLOW },
      { userAgent: 'meta-externalagent', allow: PUBLIC_ALLOW, disallow: PRIVATE_DISALLOW },
      { userAgent: 'CCBot', allow: PUBLIC_ALLOW, disallow: PRIVATE_DISALLOW },
      { userAgent: 'Yandex', allow: PUBLIC_ALLOW, disallow: PRIVATE_DISALLOW },
      { userAgent: '*', allow: PUBLIC_ALLOW, disallow: PRIVATE_DISALLOW },
    ],
    sitemap: 'https://picklypro.com/sitemap.xml',
    host: 'https://picklypro.com',
  }
}
