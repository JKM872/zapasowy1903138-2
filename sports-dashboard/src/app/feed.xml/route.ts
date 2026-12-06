import { SEO_SPORTS, SITE_ORIGIN, getSeoSport, getStaticArticles } from '@/lib/staticArticles'

export const dynamic = 'force-static'

function escapeXml(value: string): string {
  return value
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&apos;')
}

function toRfc2822(raw?: string): string {
  if (!raw) return new Date().toUTCString()
  const d = new Date(raw)
  return Number.isNaN(d.getTime()) ? new Date().toUTCString() : d.toUTCString()
}

export function GET(): Response {
  const articles = getStaticArticles().slice(0, 30)
  const buildDate = new Date().toUTCString()

  const itemsXml = articles
    .map((article) => {
      const link = `${SITE_ORIGIN}/analysis/${article.slug}`
      const sportName = getSeoSport(article.sport)?.name ?? article.sport
      const category = `${sportName} / ${article.league}`
      const description = article.deck || `${article.home} vs ${article.away} preview on Pickly`
      return [
        '    <item>',
        `      <title>${escapeXml(article.headline)}</title>`,
        `      <link>${escapeXml(link)}</link>`,
        `      <guid isPermaLink="true">${escapeXml(link)}</guid>`,
        `      <pubDate>${escapeXml(toRfc2822(article.publishedAt || article.date))}</pubDate>`,
        `      <category>${escapeXml(category)}</category>`,
        `      <description>${escapeXml(description)}</description>`,
        '    </item>',
      ].join('\n')
    })
    .join('\n')

  const xml = [
    '<?xml version="1.0" encoding="UTF-8"?>',
    '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">',
    '  <channel>',
    '    <title>PicklyPro Match Analysis &amp; Previews</title>',
    `    <link>${SITE_ORIGIN}/analysis</link>`,
    `    <atom:link href="${SITE_ORIGIN}/feed.xml" rel="self" type="application/rss+xml" />`,
    `    <description>Daily verified sports analytics, Over/Under trends, and match briefings across ${SEO_SPORTS.length} sports on PicklyPro.</description>`,
    '    <language>en-us</language>',
    `    <lastBuildDate>${escapeXml(buildDate)}</lastBuildDate>`,
    itemsXml,
    '  </channel>',
    '</rss>',
    '',
  ].join('\n')

  return new Response(xml, {
    headers: {
      'Content-Type': 'application/rss+xml; charset=utf-8',
      'Cache-Control': 'public, max-age=3600',
    },
  })
}
