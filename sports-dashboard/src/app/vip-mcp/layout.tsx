import type { Metadata } from 'next'

const TITLE = 'VIP AI MCP Server for Gemini, Claude & ChatGPT'
const DESCRIPTION =
  'Connect PicklyPro Grade A picks, live dropping odds, Over/Under tables, and 360-degree match dossiers directly to Gemini, Claude, and ChatGPT via OAuth 2.1 MCP.'

export const metadata: Metadata = {
  title: TITLE,
  description: DESCRIPTION,
  alternates: { canonical: '/vip-mcp' },
  openGraph: {
    url: '/vip-mcp',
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

export default function VipMcpLayout({ children }: { children: React.ReactNode }) {
  return children
}
