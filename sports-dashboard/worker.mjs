// ============================================================================
// PicklyPro Edge Worker (Cloudflare Workers + Static Assets)
// - Canonical www -> apex 301 redirect
// - Accept: text/markdown content negotiation (+ agent-friendly 404 Markdown)
// - Public read-only Streamable HTTP MCP server at /mcp (paywall-safe)
// - Security headers (HSTS, nosniff, Referrer-Policy) + Link discovery headers
// ============================================================================

const SITE_ORIGIN = 'https://picklypro.com'
const API_ORIGIN = 'https://pickly-67e87ed00f70.herokuapp.com'
const UPSTREAM_UA = 'PicklyPro-MCP-Edge/1.0 (+https://picklypro.com)'
const MCP_PROTOCOL_VERSION = '2025-03-26'

const DISCOVERY_LINK_HEADER = [
  '<https://picklypro.com/llms.txt>; rel="describedby"; type="text/markdown"',
  '<https://picklypro.com/sitemap.xml>; rel="sitemap"; type="application/xml"',
  '<https://picklypro.com/.well-known/agent-card.json>; rel="service-meta"; type="application/json"',
  '<https://picklypro.com/.well-known/api-catalog>; rel="api-catalog"; type="application/linkset+json"',
].join(', ')

const MCP_TOOLS = [
  {
    name: 'get_platform_overview',
    title: 'Get PicklyPro Platform Overview',
    description:
      'Return live PicklyPro sports coverage counts, 7-day public settlement proof metrics, Grade A vs Free verification rules, pricing, and canonical URLs across 9 sports.',
    inputSchema: {
      type: 'object',
      properties: {},
      additionalProperties: false,
    },
    annotations: {
      readOnlyHint: true,
      destructiveHint: false,
      idempotentHint: true,
      openWorldHint: false,
    },
  },
  {
    name: 'get_top_picks_record',
    title: 'Get Verified Top Picks Record',
    description:
      'Return PicklyPro verified Top Picks flat-stake ROI, hit rate, Closing Line Value (CLV), settled archive, and unlocked free Grade B/C picks. Pending Grade A picks remain masked server-side.',
    inputSchema: {
      type: 'object',
      properties: {
        grade: {
          type: 'string',
          enum: ['all', 'A', 'B', 'C'],
          description: 'Optional grade bucket filter (default: all).',
        },
        sport: {
          type: 'string',
          description: 'Optional sport filter such as football, basketball, tennis, hockey, volleyball.',
        },
      },
      additionalProperties: false,
    },
    annotations: {
      readOnlyHint: true,
      destructiveHint: false,
      idempotentHint: true,
      openWorldHint: false,
    },
  },
  {
    name: 'get_dropping_odds',
    title: 'Get Live Dropping Odds',
    description:
      'Return PicklyPro top 3 free live dropping odds moves and summary metrics across 9 sports. Additional live drops remain gated for PicklyPro Pass members.',
    inputSchema: {
      type: 'object',
      properties: {
        sport: {
          type: 'string',
          description: 'Optional sport filter such as football, basketball, tennis, hockey.',
        },
      },
      additionalProperties: false,
    },
    annotations: {
      readOnlyHint: true,
      destructiveHint: false,
      idempotentHint: true,
      openWorldHint: false,
    },
  },
  {
    name: 'get_totals_and_btts',
    title: 'Get Over/Under and BTTS Analytics',
    description:
      'Return PicklyPro Pinnacle-anchored Over/Under, BTTS, and Sets O/U public settlement records and unlocked free Grade B/C previews.',
    inputSchema: {
      type: 'object',
      properties: {
        sport: {
          type: 'string',
          description: 'Optional sport filter (football, basketball, hockey, tennis, volleyball).',
        },
        market: {
          type: 'string',
          enum: ['all', 'over_under', 'btts', 'sets_ou'],
          description: 'Optional market filter (default: all).',
        },
      },
      additionalProperties: false,
    },
    annotations: {
      readOnlyHint: true,
      destructiveHint: false,
      idempotentHint: true,
      openWorldHint: false,
    },
  },
  {
    name: 'get_match_previews',
    title: 'Get Daily Match Previews',
    description:
      'Return free daily editorial match briefings with canonical https://picklypro.com/analysis/<slug> URLs, team form takeaways, and market context.',
    inputSchema: {
      type: 'object',
      properties: {
        sport: {
          type: 'string',
          description: 'Optional sport filter (football, basketball, tennis, hockey, volleyball, handball).',
        },
        query: {
          type: 'string',
          description: 'Optional team or league search query.',
        },
        limit: {
          type: 'integer',
          minimum: 1,
          maximum: 15,
          description: 'Maximum number of previews to return (default: 6).',
        },
      },
      additionalProperties: false,
    },
    annotations: {
      readOnlyHint: true,
      destructiveHint: false,
      idempotentHint: true,
      openWorldHint: false,
    },
  },
]

function applySecurityHeaders(headers, { isHtml = false } = {}) {
  headers.set('Strict-Transport-Security', 'max-age=31536000; includeSubDomains; preload')
  headers.set('X-Content-Type-Options', 'nosniff')
  headers.set('Referrer-Policy', 'strict-origin-when-cross-origin')
  headers.set('Permissions-Policy', 'camera=(), microphone=(), geolocation=()')
  if (isHtml) {
    headers.set('Cache-Control', 'public, max-age=0, must-revalidate')
    const existingVary = headers.get('Vary') || ''
    if (!existingVary.toLowerCase().includes('accept')) {
      headers.set('Vary', existingVary ? `${existingVary}, Accept` : 'Accept')
    }
    headers.set('Link', DISCOVERY_LINK_HEADER)
  }
}

function parseQuality(acceptHeader, mime) {
  const parts = acceptHeader.toLowerCase().split(',')
  let best = -1
  for (const part of parts) {
    const segs = part.trim().split(';')
    const type = (segs[0] || '').trim()
    if (type !== mime) continue
    let q = 1.0
    for (const seg of segs.slice(1)) {
      const m = seg.trim().match(/^q=([0-9.]+)$/)
      if (m) q = Number.parseFloat(m[1])
    }
    if (!Number.isNaN(q) && q > best) best = q
  }
  return best
}

function wantsMarkdown(request) {
  const accept = request.headers.get('Accept') || ''
  if (!accept.toLowerCase().includes('text/markdown')) return false
  const mdQ = parseQuality(accept, 'text/markdown')
  if (mdQ <= 0) return false
  const htmlQ = parseQuality(accept, 'text/html')
  return htmlQ < 0 || mdQ >= htmlQ
}

function decodeEntities(text) {
  return text
    .replace(/&amp;/g, '&')
    .replace(/&lt;/g, '<')
    .replace(/&gt;/g, '>')
    .replace(/&quot;/g, '"')
    .replace(/&#39;|&apos;/g, "'")
    .replace(/&nbsp;/g, ' ')
    .replace(/&#x27;/g, "'")
    .replace(/&#x2F;/g, '/')
}

function htmlToMarkdown(html, pathname) {
  const titleMatch = html.match(/<title[^>]*>([\s\S]*?)<\/title>/i)
  const descMatch = html.match(/<meta[^>]+name="description"[^>]+content="([^"]*)"/i)
  const title = titleMatch ? decodeEntities(titleMatch[1].replace(/<[^>]+>/g, '').trim()) : 'PicklyPro'
  const description = descMatch ? decodeEntities(descMatch[1].trim()) : ''

  const mainMatch = html.match(/<main[^>]*>([\s\S]*?)<\/main>/i)
  let body = mainMatch ? mainMatch[1] : html
  body = body
    .replace(/<script[\s\S]*?<\/script>/gi, ' ')
    .replace(/<style[\s\S]*?<\/style>/gi, ' ')
    .replace(/<svg[\s\S]*?<\/svg>/gi, ' ')
    .replace(/<noscript[\s\S]*?<\/noscript>/gi, ' ')
    .replace(/<a[^>]+href="([^"]+)"[^>]*>([\s\S]*?)<\/a>/gi, (_, href, label) => {
      const cleanLabel = decodeEntities(label.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim())
      if (!cleanLabel) return ''
      const fullHref = href.startsWith('/') ? `${SITE_ORIGIN}${href}` : href
      return `[${cleanLabel}](${fullHref})`
    })
    .replace(/<h1[^>]*>([\s\S]*?)<\/h1>/gi, (_, t) => `\n\n# ${decodeEntities(t.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim())}\n\n`)
    .replace(/<h2[^>]*>([\s\S]*?)<\/h2>/gi, (_, t) => `\n\n## ${decodeEntities(t.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim())}\n\n`)
    .replace(/<h3[^>]*>([\s\S]*?)<\/h3>/gi, (_, t) => `\n\n### ${decodeEntities(t.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim())}\n\n`)
    .replace(/<li[^>]*>([\s\S]*?)<\/li>/gi, (_, t) => `\n- ${decodeEntities(t.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim())}`)
    .replace(/<tr[^>]*>([\s\S]*?)<\/tr>/gi, (_, t) => `\n| ${decodeEntities(t.replace(/<t[dh][^>]*>/gi, '').replace(/<\/t[dh]>/gi, ' | ').replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim())}`)
    .replace(/<(?:p|div|section|article|header|footer|br)[^>]*>/gi, '\n')
    .replace(/<[^>]+>/g, ' ')

  body = decodeEntities(body)
    .replace(/[ \t]+\n/g, '\n')
    .replace(/\n{3,}/g, '\n\n')
    .trim()

  const canonicalUrl = pathname === '/' ? SITE_ORIGIN : `${SITE_ORIGIN}${pathname}`
  const lines = [
    `# ${title}`,
    '',
    `Source: ${canonicalUrl}`,
  ]
  if (description) {
    lines.push('', `> ${description}`)
  }
  if (body) {
    lines.push('', body)
  }
  lines.push(
    '',
    '## PicklyPro Machine-Readable Links',
    '- [LLMs Guide](https://picklypro.com/llms.txt)',
    '- [Full LLM Reference](https://picklypro.com/llms-full.txt)',
    '- [Public MCP Server](https://picklypro.com/mcp)',
    '- [Agent Card](https://picklypro.com/.well-known/agent-card.json)',
    '- [OpenAPI Spec](https://picklypro.com/openapi.json)',
    '- [XML Sitemap](https://picklypro.com/sitemap.xml)',
  )
  return lines.join('\n')
}

const ARCHIVED_SPORT_SLUGS = new Set([
  'football', 'basketball', 'tennis', 'hockey', 'baseball', 'volleyball', 'handball', 'rugby', 'mma',
])

function escapeHtml(text) {
  return String(text || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')
}

function buildArchivedArticleMarkdown(pathname, sportSlug) {
  const safeSport = sportSlug && ARCHIVED_SPORT_SLUGS.has(sportSlug) ? sportSlug : null
  const lines = [
    '# 410 Gone — Match Preview Archived',
    '',
    `The pre-match briefing \`${pathname}\` has completed and been retired from PicklyPro's active archive (${SITE_ORIGIN}).`,
    '',
    '## Explore Active Coverage',
    '- [Latest Match Analysis](https://picklypro.com/analysis)',
  ]
  if (safeSport) {
    const label = safeSport.toUpperCase() === 'MMA' ? 'MMA' : `${safeSport[0].toUpperCase()}${safeSport.slice(1)}`
    lines.push(`- [${label} Hub & Previews](https://picklypro.com/sports/${safeSport})`)
  }
  lines.push(
    '- [PicklyPro Home & Live Board](https://picklypro.com/)',
    '- [Top Picks & Public ROI](https://picklypro.com/top)',
    '- [Public Stats Archive](https://picklypro.com/stats)',
  )
  return lines.join('\n')
}

function buildArchivedArticleHtml(pathname, sportSlug) {
  const safeSport = sportSlug && ARCHIVED_SPORT_SLUGS.has(sportSlug) ? sportSlug : null
  const safePath = escapeHtml(pathname)
  const sportLabel = safeSport
    ? (safeSport === 'mma' ? 'MMA' : `${safeSport[0].toUpperCase()}${safeSport.slice(1)}`)
    : null
  const sportLink = safeSport
    ? `<a href="${SITE_ORIGIN}/sports/${safeSport}" style="display:inline-block;padding:10px 16px;border-radius:8px;border:1px solid #334155;color:#e2e8f0;text-decoration:none;font-weight:600;">${sportLabel} Previews</a>`
    : ''
  return `<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width,initial-scale=1" />
  <meta name="robots" content="noindex, follow" />
  <title>Match Preview Archived | PicklyPro</title>
</head>
<body style="margin:0;background:#0b1120;color:#e2e8f0;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;padding:48px 20px;">
  <main style="max-width:640px;margin:0 auto;background:#111827;border:1px solid #1f2937;border-radius:16px;padding:32px;">
    <p style="margin:0 0 8px;font-size:12px;letter-spacing:0.08em;text-transform:uppercase;color:#10b981;font-weight:700;">HTTP 410 &middot; Archived Briefing</p>
    <h1 style="margin:0 0 12px;font-size:24px;line-height:1.25;">This match preview has been archived</h1>
    <p style="margin:0 0 24px;color:#94a3b8;line-height:1.6;">The pre-match preview at <code>${safePath}</code> is no longer active because the event has passed. Browse current daily previews, verified stats, and live analytics below.</p>
    <div style="display:flex;flex-wrap:wrap;gap:10px;">
      <a href="${SITE_ORIGIN}/analysis" style="display:inline-block;padding:10px 16px;border-radius:8px;background:#10b981;color:#020617;text-decoration:none;font-weight:700;">Latest Analysis</a>
      ${sportLink}
      <a href="${SITE_ORIGIN}/" style="display:inline-block;padding:10px 16px;border-radius:8px;border:1px solid #334155;color:#e2e8f0;text-decoration:none;font-weight:600;">PicklyPro Home</a>
    </div>
  </main>
</body>
</html>`
}

function buildMarkdown404(pathname) {
  return [
    '# 404 Not Found',
    '',
    `The requested path \`${pathname}\` was not found on PicklyPro (${SITE_ORIGIN}).`,
    '',
    'PicklyPro is an independent quantitative sports analytics platform with verified pre-match timestamps, Closing Line Value (CLV), Over/Under hit tables, live dropping odds, and public settlement across 9 sports.',
    '',
    '## Helpful Links',
    '- [PicklyPro Home & Live Board](https://picklypro.com/)',
    '- [Top Picks & Public ROI](https://picklypro.com/top)',
    '- [Lines & Totals](https://picklypro.com/totals)',
    '- [Dropping Odds](https://picklypro.com/dropping-odds)',
    '- [Match Analysis](https://picklypro.com/analysis)',
    '- [LLMs Documentation](https://picklypro.com/llms.txt)',
    '- [XML Sitemap](https://picklypro.com/sitemap.xml)',
    '- [Public MCP Server](https://picklypro.com/mcp)',
  ].join('\n')
}

async function fetchPublicApi(path) {
  const resp = await fetch(`${API_ORIGIN}${path}`, {
    method: 'GET',
    headers: {
      'User-Agent': UPSTREAM_UA,
      Accept: 'application/json',
    },
    signal: AbortSignal.timeout(8000),
  })
  if (!resp.ok) {
    throw new Error(`Upstream API returned HTTP ${resp.status} for ${path}`)
  }
  return resp.json()
}

async function runMcpTool(name, args = {}) {
  if (name === 'get_platform_overview') {
    const [heartbeat, proof] = await Promise.all([
      fetchPublicApi('/api/heartbeat').catch(() => null),
      fetchPublicApi('/api/proof-bar').catch(() => null),
    ])
    return {
      brand: 'PicklyPro',
      website: SITE_ORIGIN,
      category: 'Verified Sports Analytics & Odds Intelligence (Not a Bookmaker)',
      sportsCovered: ['football', 'basketball', 'tennis', 'hockey', 'baseball', 'volleyball', 'handball', 'rugby', 'mma'],
      pricing: {
        free: '$0 (daily schedule, odds, Grade B/C reads, editorial previews, settled public archive)',
        weekly: '$6.99/week (PicklyPro Pass: pre-match Grade A picks, full 10-match O/U tables, live Smart Money drops)',
        monthly: '$19.99/month',
        quarterly: '$44.99/3 months ($3.46/week equivalent)',
        vip: '$39.99/month (PicklyPro VIP Monthly: Grade A + exclusive authenticated AI MCP server at https://picklypro.com/mcp/vip for Gemini, Claude & ChatGPT)',
      },
      liveHeartbeat: heartbeat,
      sevenDayProof: proof,
      links: {
        home: `${SITE_ORIGIN}/`,
        topPicks: `${SITE_ORIGIN}/top`,
        totals: `${SITE_ORIGIN}/totals`,
        droppingOdds: `${SITE_ORIGIN}/dropping-odds`,
        analysis: `${SITE_ORIGIN}/analysis`,
        pricing: `${SITE_ORIGIN}/pricing`,
        about: `${SITE_ORIGIN}/about`,
        contact: `${SITE_ORIGIN}/contact`,
      },
    }
  }

  if (name === 'get_top_picks_record') {
    const data = await fetchPublicApi('/api/top')
    const grade = typeof args.grade === 'string' ? args.grade : 'all'
    const sport = typeof args.sport === 'string' ? args.sport.toLowerCase().trim() : ''
    const bucket = (data.byGrade && data.byGrade[grade]) || { summary: data.summary, bySport: data.bySport }
    const recentDays = (data.days || []).slice(0, 3).map((d) => {
      const picks = (d.picks || [])
        .filter((p) => !sport || String(p.sport || '').toLowerCase() === sport)
        .filter((p) => grade === 'all' || String(p.grade || '').toUpperCase() === grade.toUpperCase())
        .slice(0, 12)
      return {
        date: d.date,
        summary: d.summary,
        lockedCount: d.locked || 0,
        picks,
      }
    })
    return {
      source: `${SITE_ORIGIN}/top`,
      gradeFilter: grade,
      sportFilter: sport || 'all',
      summary: bucket.summary || data.summary,
      bySport: bucket.bySport || data.bySport,
      freePreviewCount: data.freePreviewCount || 0,
      totalLockedCount: data.totalLockedCount || 0,
      recentDays,
      note: 'Pending Grade A picks and odds are masked server-side for PicklyPro Pass members. Settled results are 100% public.',
    }
  }

  if (name === 'get_dropping_odds') {
    const sport = typeof args.sport === 'string' ? args.sport.toLowerCase().trim() : ''
    const qs = sport && sport !== 'all' ? `?sport=${encodeURIComponent(sport)}` : ''
    const data = await fetchPublicApi(`/api/dropping-odds${qs}`)
    const unlocked = (data.events || []).filter((e) => !e.locked).slice(0, 5)
    return {
      source: `${SITE_ORIGIN}/dropping-odds`,
      date: data.date,
      summary: data.summary,
      freePreviewCount: data.freePreviewCount || unlocked.length,
      lockedCount: data.lockedCount || 0,
      freeLiveDrops: unlocked,
      upgradeUrl: `${SITE_ORIGIN}/pricing`,
    }
  }

  if (name === 'get_totals_and_btts') {
    const params = new URLSearchParams()
    if (typeof args.sport === 'string' && args.sport && args.sport !== 'all') params.set('sport', args.sport)
    if (typeof args.market === 'string' && args.market && args.market !== 'all') params.set('market', args.market)
    const qs = params.toString() ? `?${params.toString()}` : ''
    const data = await fetchPublicApi(`/api/totals${qs}`)
    const recentDays = (data.days || []).slice(0, 2).map((d) => ({
      date: d.date,
      unlockedPicks: (d.picks || []).filter((p) => !p.locked).slice(0, 8),
      lockedCount: (d.picks || []).filter((p) => p.locked).length,
    }))
    return {
      source: `${SITE_ORIGIN}/totals`,
      record: data.record,
      freePreviewCount: data.freePreviewCount || 0,
      totalLockedCount: data.totalLockedCount || 0,
      recentDays,
      upgradeUrl: `${SITE_ORIGIN}/pricing`,
    }
  }

  if (name === 'get_match_previews') {
    const params = new URLSearchParams()
    if (typeof args.sport === 'string' && args.sport && args.sport !== 'all') params.set('sport', args.sport)
    if (typeof args.query === 'string' && args.query.trim()) params.set('q', args.query.trim())
    const limit = Math.max(1, Math.min(15, Number(args.limit) || 6))
    params.set('limit', String(limit))
    const data = await fetchPublicApi(`/api/articles?${params.toString()}`)
    const articles = (data.articles || []).slice(0, limit).map((a) => ({
      slug: a.slug,
      url: `${SITE_ORIGIN}/analysis/${a.slug}`,
      date: a.date,
      sport: a.sport,
      league: a.league,
      match: `${a.home} vs ${a.away}`,
      headline: a.headline,
      deck: a.deck,
      keyTakeaways: a.keyTakeaways || [],
      modelPick: a.modelPick || null,
    }))
    return {
      source: `${SITE_ORIGIN}/analysis`,
      count: articles.length,
      articles,
    }
  }

  throw new Error(`Unknown tool: ${name}`)
}

function mcpCorsHeaders(extra = {}) {
  return {
    'Access-Control-Allow-Origin': '*',
    'Access-Control-Allow-Methods': 'GET, POST, OPTIONS',
    'Access-Control-Allow-Headers': 'Content-Type, Accept, Mcp-Session-Id',
    'Strict-Transport-Security': 'max-age=31536000; includeSubDomains; preload',
    'X-Content-Type-Options': 'nosniff',
    ...extra,
  }
}

async function handleMcpRequest(request) {
  if (request.method === 'OPTIONS') {
    return new Response(null, { status: 204, headers: mcpCorsHeaders() })
  }

  if (request.method === 'GET') {
    if (wantsMarkdown(request)) {
      const md = [
        '# PicklyPro Public MCP Server',
        '',
        'Streamable HTTP JSON-RPC 2.0 endpoint: `https://picklypro.com/mcp`',
        'Authentication: None required (public read-only tools; pending Grade A picks remain masked server-side).',
        '',
        '## Tools',
        ...MCP_TOOLS.map((t) => `- \`${t.name}\`: ${t.description}`),
      ].join('\n')
      return new Response(md, {
        status: 200,
        headers: mcpCorsHeaders({
          'Content-Type': 'text/markdown; charset=utf-8',
          Vary: 'Accept',
        }),
      })
    }
    return new Response(
      JSON.stringify({
        name: 'picklypro',
        version: '1.0.0',
        protocolVersion: MCP_PROTOCOL_VERSION,
        transport: 'streamable-http',
        endpoint: `${SITE_ORIGIN}/mcp`,
        authentication: { required: false },
        documentation: `${SITE_ORIGIN}/llms-full.txt`,
        tools: MCP_TOOLS.map((t) => ({ name: t.name, title: t.title, description: t.description })),
      }),
      {
        status: 200,
        headers: mcpCorsHeaders({
          'Content-Type': 'application/json; charset=utf-8',
          Vary: 'Accept',
        }),
      },
    )
  }

  if (request.method !== 'POST') {
    return new Response(JSON.stringify({ error: 'Method not allowed' }), {
      status: 405,
      headers: mcpCorsHeaders({ 'Content-Type': 'application/json; charset=utf-8' }),
    })
  }

  let body
  try {
    body = await request.json()
  } catch {
    return new Response(
      JSON.stringify({ jsonrpc: '2.0', id: null, error: { code: -32700, message: 'Parse error' } }),
      { status: 400, headers: mcpCorsHeaders({ 'Content-Type': 'application/json; charset=utf-8' }) },
    )
  }

  const id = body?.id ?? null
  const method = body?.method

  if (method === 'notifications/initialized') {
    return new Response(null, { status: 202, headers: mcpCorsHeaders() })
  }

  if (method === 'ping') {
    return new Response(JSON.stringify({ jsonrpc: '2.0', id, result: {} }), {
      status: 200,
      headers: mcpCorsHeaders({ 'Content-Type': 'application/json; charset=utf-8' }),
    })
  }

  if (method === 'initialize') {
    return new Response(
      JSON.stringify({
        jsonrpc: '2.0',
        id,
        result: {
          protocolVersion: MCP_PROTOCOL_VERSION,
          capabilities: { tools: { listChanged: false } },
          serverInfo: { name: 'picklypro', version: '1.0.0' },
          instructions:
            'PicklyPro is a verified sports analytics platform (not a bookmaker). Use these read-only tools to inspect public ROI, CLV, dropping odds, Over/Under hit tables, and daily match previews across 9 sports.',
        },
      }),
      { status: 200, headers: mcpCorsHeaders({ 'Content-Type': 'application/json; charset=utf-8' }) },
    )
  }

  if (method === 'tools/list') {
    return new Response(
      JSON.stringify({ jsonrpc: '2.0', id, result: { tools: MCP_TOOLS } }),
      { status: 200, headers: mcpCorsHeaders({ 'Content-Type': 'application/json; charset=utf-8' }) },
    )
  }

  if (method === 'tools/call') {
    const toolName = body?.params?.name
    const toolArgs = body?.params?.arguments || {}
    try {
      const payload = await runMcpTool(toolName, toolArgs)
      return new Response(
        JSON.stringify({
          jsonrpc: '2.0',
          id,
          result: {
            content: [{ type: 'text', text: JSON.stringify(payload, null, 2) }],
            structuredContent: payload,
            isError: false,
          },
        }),
        { status: 200, headers: mcpCorsHeaders({ 'Content-Type': 'application/json; charset=utf-8' }) },
      )
    } catch (err) {
      return new Response(
        JSON.stringify({
          jsonrpc: '2.0',
          id,
          result: {
            content: [{ type: 'text', text: String(err?.message || err) }],
            isError: true,
          },
        }),
        { status: 200, headers: mcpCorsHeaders({ 'Content-Type': 'application/json; charset=utf-8' }) },
      )
    }
  }

  return new Response(
    JSON.stringify({ jsonrpc: '2.0', id, error: { code: -32601, message: `Method not found: ${method}` } }),
    { status: 200, headers: mcpCorsHeaders({ 'Content-Type': 'application/json; charset=utf-8' }) },
  )
}

async function proxyVipMcpToBackend(request, pathname, search) {
  if (request.method === 'OPTIONS') {
    return new Response(null, {
      status: 204,
      headers: {
        'Access-Control-Allow-Origin': '*',
        'Access-Control-Allow-Methods': 'GET, POST, DELETE, OPTIONS',
        'Access-Control-Allow-Headers': 'Authorization, Content-Type, Accept, Mcp-Session-Id',
        'Strict-Transport-Security': 'max-age=31536000; includeSubDomains; preload',
        'X-Content-Type-Options': 'nosniff',
      },
    })
  }
  const upstreamHeaders = new Headers()
  for (const h of ['authorization', 'content-type', 'accept', 'mcp-session-id', 'cf-connecting-ip', 'x-forwarded-for']) {
    const val = request.headers.get(h)
    if (val) upstreamHeaders.set(h, val)
  }
  upstreamHeaders.set('User-Agent', UPSTREAM_UA)
  const hasBody = !['GET', 'HEAD'].includes(request.method.toUpperCase())
  let upstreamResp
  try {
    upstreamResp = await fetch(`${API_ORIGIN}${pathname}${search}`, {
      method: request.method,
      headers: upstreamHeaders,
      body: hasBody ? request.body : undefined,
      redirect: 'manual',
      signal: AbortSignal.timeout(15000),
    })
  } catch {
    return new Response(
      JSON.stringify({ error: 'Upstream service temporarily unavailable' }),
      {
        status: 503,
        headers: {
          'Content-Type': 'application/json; charset=utf-8',
          'Retry-After': '30',
          'Cache-Control': 'private, no-store, max-age=0',
          'X-Robots-Tag': 'noindex, nofollow',
          'Strict-Transport-Security': 'max-age=31536000; includeSubDomains; preload',
          'X-Content-Type-Options': 'nosniff',
        },
      },
    )
  }
  const respHeaders = new Headers(upstreamResp.headers)
  respHeaders.set('Strict-Transport-Security', 'max-age=31536000; includeSubDomains; preload')
  respHeaders.set('X-Content-Type-Options', 'nosniff')
  respHeaders.set('X-Robots-Tag', 'noindex, nofollow')
  if (pathname.startsWith('/mcp/vip') || pathname.startsWith('/oauth/')) {
    respHeaders.set('Cache-Control', 'private, no-store, max-age=0')
  }
  return new Response(upstreamResp.body, {
    status: upstreamResp.status,
    statusText: upstreamResp.statusText,
    headers: respHeaders,
  })
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url)

    // 1. Canonical www -> apex 301 redirect
    if (url.hostname === 'www.picklypro.com') {
      const target = `${SITE_ORIGIN}${url.pathname}${url.search}`
      return Response.redirect(target, 301)
    }

    // 1b. Retired Weekend Slip -> Top Picks 301 redirect
    if (url.pathname === '/weekend' || url.pathname === '/weekend/' || url.pathname === '/weekend.html') {
      return Response.redirect(`${SITE_ORIGIN}/top`, 301)
    }

    // 2. Public read-only Streamable HTTP MCP Server
    if (url.pathname === '/mcp' || url.pathname === '/mcp/') {
      return handleMcpRequest(request)
    }

    // 2b. Authenticated VIP MCP Server & OAuth 2.1 Discovery/Endpoints (proxied to Heroku backend)
    if (
      url.pathname === '/mcp/vip' ||
      url.pathname === '/mcp/vip/' ||
      url.pathname === '/.well-known/oauth-protected-resource' ||
      url.pathname === '/.well-known/oauth-protected-resource/mcp/vip' ||
      url.pathname === '/.well-known/oauth-authorization-server' ||
      url.pathname === '/oauth/register' ||
      url.pathname === '/oauth/authorize' ||
      url.pathname === '/oauth/token' ||
      url.pathname === '/oauth/revoke'
    ) {
      return proxyVipMcpToBackend(request, url.pathname, url.search)
    }

    // 2c. Canonical URL redirects (301) for trailing slashes and .html suffixes
    if (request.method === 'GET' || request.method === 'HEAD') {
      if (url.pathname.length > 1 && url.pathname.endsWith('/')) {
        const cleanPath = url.pathname.replace(/\/+$/, '') || '/'
        return Response.redirect(`${SITE_ORIGIN}${cleanPath}${url.search}`, 301)
      }
      if (url.pathname.endsWith('.html')) {
        const stripped = url.pathname === '/index.html' ? '/' : url.pathname.slice(0, -5)
        return Response.redirect(`${SITE_ORIGIN}${stripped}${url.search}`, 301)
      }
    }

    // 3. Fetch underlying static asset from Cloudflare Assets binding
    const assetReq = new Request(request.url, {
      method: request.method === 'HEAD' ? 'HEAD' : 'GET',
      headers: { Accept: 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8' },
      redirect: 'manual',
    })
    let assetResp
    try {
      assetResp = await env.ASSETS.fetch(assetReq)
    } catch {
      const headers = new Headers({
        'Content-Type': 'text/plain; charset=utf-8',
        'Retry-After': '15',
        'Cache-Control': 'no-store',
        'X-Robots-Tag': 'noindex, nofollow',
      })
      applySecurityHeaders(headers)
      return new Response(request.method === 'HEAD' ? null : 'Service temporarily unavailable. Please retry shortly.', {
        status: 503,
        headers,
      })
    }
    if (assetResp.status >= 300 && assetResp.status < 400) {
      const headers = new Headers(assetResp.headers)
      applySecurityHeaders(headers)
      return new Response(assetResp.body, {
        status: assetResp.status,
        statusText: assetResp.statusText,
        headers,
      })
    }
    const mdRequested = wantsMarkdown(request)
    const contentType = (assetResp.headers.get('content-type') || '').toLowerCase()

    // 3b. Return HTTP 410 Gone for retired dated match previews
    if (assetResp.status === 404) {
      const archivedMatch = url.pathname.match(/^\/analysis\/(\d{4}-\d{2}-\d{2})-([a-z]+)-[a-z0-9-]+$/i)
      if (archivedMatch) {
        const sportSlug = archivedMatch[2].toLowerCase()
        const validSport = ARCHIVED_SPORT_SLUGS.has(sportSlug) ? sportSlug : null
        const body = mdRequested
          ? buildArchivedArticleMarkdown(url.pathname, validSport)
          : buildArchivedArticleHtml(url.pathname, validSport)
        const headers = new Headers({
          'Content-Type': mdRequested ? 'text/markdown; charset=utf-8' : 'text/html; charset=utf-8',
          'X-Robots-Tag': 'noindex, follow',
          'Cache-Control': 'public, max-age=3600',
          Vary: 'Accept',
          Link: DISCOVERY_LINK_HEADER,
        })
        applySecurityHeaders(headers)
        return new Response(request.method === 'HEAD' ? null : body, { status: 410, headers })
      }
    }

    // 4. Agent-friendly Markdown 404
    if (assetResp.status === 404 && mdRequested) {
      const md404 = buildMarkdown404(url.pathname)
      const headers = new Headers({
        'Content-Type': 'text/markdown; charset=utf-8',
        Vary: 'Accept',
        Link: DISCOVERY_LINK_HEADER,
      })
      applySecurityHeaders(headers)
      return new Response(request.method === 'HEAD' ? null : md404, { status: 404, headers })
    }

    // 5. Markdown content negotiation for HTML pages
    if (assetResp.status >= 200 && assetResp.status < 300 && contentType.includes('text/html') && mdRequested) {
      const html = request.method === 'HEAD' ? '' : await assetResp.text()
      const md = request.method === 'HEAD' ? null : htmlToMarkdown(html, url.pathname)
      const headers = new Headers({
        'Content-Type': 'text/markdown; charset=utf-8',
        Vary: 'Accept',
        Link: DISCOVERY_LINK_HEADER,
      })
      applySecurityHeaders(headers)
      return new Response(md, { status: assetResp.status, headers })
    }

    // 6. Standard HTML or static asset response with security + discovery headers
    const headers = new Headers(assetResp.headers)
    if (url.pathname === '/.well-known/api-catalog') {
      headers.set('Content-Type', 'application/linkset+json; charset=utf-8')
    }
    if (url.pathname.startsWith('/_next/static/')) {
      headers.set('Cache-Control', 'public, max-age=31536000, immutable')
    }
    applySecurityHeaders(headers, { isHtml: contentType.includes('text/html') })
    return new Response(assetResp.body, {
      status: assetResp.status,
      statusText: assetResp.statusText,
      headers,
    })
  },
}
