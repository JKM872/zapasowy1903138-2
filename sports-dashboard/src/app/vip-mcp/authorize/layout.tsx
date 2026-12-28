import type { Metadata } from 'next'

export const metadata: Metadata = {
  title: 'Authorize VIP AI MCP',
  description: 'Authorize your PicklyPro VIP account to connect Gemini, Claude, or ChatGPT.',
  robots: { index: false, follow: false },
  alternates: { canonical: '/vip-mcp/authorize' },
}

export default function VipMcpAuthorizeLayout({ children }: { children: React.ReactNode }) {
  return children
}
