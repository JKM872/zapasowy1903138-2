'use client'

import {
  ArrowDown,
  ArrowRight,
  Check,
  ChevronRight,
  Copy,
  Crown,
  Loader2,
  MessageSquare,
  ShieldCheck,
  Sparkles,
  Terminal,
} from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { cn } from '@/lib/utils'

export type ClientTabId = 'gemini' | 'claude' | 'chatgpt' | 'grok' | 'antigravity'

export function GeminiLogo({ className = 'h-4 w-4' }: { className?: string }) {
  return <img src="/icons/ai/gemini.svg" alt="" className={cn('shrink-0', className)} aria-hidden="true" />
}

export function ClaudeLogo({ className = 'h-4 w-4' }: { className?: string }) {
  return <img src="/icons/ai/claude.svg" alt="" className={cn('shrink-0', className)} aria-hidden="true" />
}

export function AntigravityLogo({ className = 'h-4 w-4' }: { className?: string }) {
  return <img src="/icons/ai/antigravity.svg" alt="" className={cn('shrink-0', className)} aria-hidden="true" />
}

export function ChatGptLogo({ className = 'h-4 w-4' }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="currentColor"
      fillRule="evenodd"
      className={cn('shrink-0 text-foreground', className)}
      aria-hidden="true"
    >
      <path d="M9.205 8.658v-2.26c0-.19.072-.333.238-.428l4.543-2.616c.619-.357 1.356-.523 2.117-.523 2.854 0 4.662 2.212 4.662 4.566 0 .167 0 .357-.024.547l-4.71-2.759a.797.797 0 00-.856 0l-5.97 3.473zm10.609 8.8V12.06c0-.333-.143-.57-.429-.737l-5.97-3.473 1.95-1.118a.433.433 0 01.476 0l4.543 2.617c1.309.76 2.189 2.378 2.189 3.948 0 1.808-1.07 3.473-2.76 4.163zM7.802 12.703l-1.95-1.142c-.167-.095-.239-.238-.239-.428V5.899c0-2.545 1.95-4.472 4.591-4.472 1 0 1.927.333 2.712.928L8.23 5.067c-.285.166-.428.404-.428.737v6.898zM12 15.128l-2.795-1.57v-3.33L12 8.658l2.795 1.57v3.33L12 15.128zm1.796 7.23c-1 0-1.927-.332-2.712-.927l4.686-2.712c.285-.166.428-.404.428-.737v-6.898l1.974 1.142c.167.095.238.238.238.428v5.233c0 2.545-1.974 4.472-4.614 4.472zm-5.637-5.303l-4.544-2.617c-1.308-.761-2.188-2.378-2.188-3.948A4.482 4.482 0 014.21 6.327v5.423c0 .333.143.571.428.738l5.947 3.449-1.95 1.118a.432.432 0 01-.476 0zm-.262 3.9c-2.688 0-4.662-2.021-4.662-4.519 0-.19.024-.38.047-.57l4.686 2.71c.286.167.571.167.856 0l5.97-3.448v2.26c0 .19-.07.333-.237.428l-4.543 2.616c-.619.357-1.356.523-2.117.523zm5.899 2.83a5.947 5.947 0 005.827-4.756C22.287 18.339 24 15.84 24 13.296c0-1.665-.713-3.282-1.998-4.448.119-.5.19-.999.19-1.498 0-3.401-2.759-5.947-5.946-5.947-.642 0-1.26.095-1.88.31A5.962 5.962 0 0010.205 0a5.947 5.947 0 00-5.827 4.757C1.713 5.447 0 7.945 0 10.49c0 1.666.713 3.283 1.998 4.448-.119.5-.19 1-.19 1.499 0 3.401 2.759 5.946 5.946 5.946.642 0 1.26-.095 1.88-.309a5.96 5.96 0 004.162 1.713z" />
    </svg>
  )
}

export function GrokLogo({ className = 'h-4 w-4' }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="currentColor"
      fillRule="evenodd"
      className={cn('shrink-0 text-foreground', className)}
      aria-hidden="true"
    >
      <path d="M9.27 15.29l7.978-5.897c.391-.29.95-.177 1.137.272.98 2.369.542 5.215-1.41 7.169-1.951 1.954-4.667 2.382-7.149 1.406l-2.711 1.257c3.889 2.661 8.611 2.003 11.562-.953 2.341-2.344 3.066-5.539 2.388-8.42l.006.007c-.983-4.232.242-5.924 2.75-9.383.06-.082.12-.164.179-.248l-3.301 3.305v-.01L9.267 15.292M7.623 16.723c-2.792-2.67-2.31-6.801.071-9.184 1.761-1.763 4.647-2.483 7.166-1.425l2.705-1.25a7.808 7.808 0 00-1.829-1A8.975 8.975 0 005.984 5.83c-2.533 2.536-3.33 6.436-1.962 9.764 1.022 2.487-.653 4.246-2.34 6.022-.599.63-1.199 1.259-1.682 1.925l7.62-6.815" />
    </svg>
  )
}

const CLIENT_STRIP_ITEMS: {
  id: ClientTabId
  label: string
  renderLogo: (className?: string) => React.ReactNode
}[] = [
  { id: 'gemini', label: 'Google Gemini', renderLogo: (c) => <GeminiLogo className={c} /> },
  { id: 'claude', label: 'Claude', renderLogo: (c) => <ClaudeLogo className={c} /> },
  { id: 'chatgpt', label: 'ChatGPT', renderLogo: (c) => <ChatGptLogo className={c} /> },
  { id: 'grok', label: 'Grok / Grok Build', renderLogo: (c) => <GrokLogo className={c} /> },
  { id: 'antigravity', label: 'Antigravity / CLI', renderLogo: (c) => <AntigravityLogo className={c} /> },
]

export function AiClientsLogoStrip({
  activeTab,
  onSelect,
}: {
  activeTab: ClientTabId
  onSelect: (tab: ClientTabId) => void
}) {
  return (
    <div className="space-y-2 pt-1">
      <p className="text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
        Works natively with your AI assistant
      </p>
      <div className="flex flex-wrap items-center gap-2">
        {CLIENT_STRIP_ITEMS.map((item) => {
          const isSelected = activeTab === item.id
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => onSelect(item.id)}
              className={cn(
                'inline-flex items-center gap-2 rounded-lg border px-2.5 py-1.5 text-xs font-semibold transition-colors',
                isSelected
                  ? 'border-amber-400/50 bg-amber-400/10 text-foreground'
                  : 'border-border/80 bg-background/70 text-muted-foreground hover:border-emerald-500/40 hover:text-foreground',
              )}
            >
              {item.renderLogo('h-4 w-4')}
              <span>{item.label}</span>
            </button>
          )
        })}
      </div>
    </div>
  )
}

const EXAMPLE_PROMPT =
  'Fetch today PicklyPro Grade A picks, check live web news for late injuries, starting goalies and confirmed lineups, then rank the top 3 PLAY picks and flag any PASS traps.'

interface AiMcpSetupGuideProps {
  endpoint: string
  cliSnippet: string
  freshToken?: string | null
  hasVipAccess: boolean
  holidayActive: boolean
  checkoutLoading: boolean
  selectedClient: ClientTabId
  onSelectClient: (tab: ClientTabId) => void
  onCopy: (value: string, label: string) => void
  onUpgrade: () => void
}

const GUIDE_TABS: {
  id: ClientTabId
  name: string
  badge: string
  renderLogo: (className?: string) => React.ReactNode
}[] = [
  { id: 'gemini', name: 'Google Gemini', badge: 'OAuth 2.1', renderLogo: (c) => <GeminiLogo className={c} /> },
  { id: 'claude', name: 'Claude', badge: 'OAuth 2.1', renderLogo: (c) => <ClaudeLogo className={c} /> },
  { id: 'chatgpt', name: 'ChatGPT', badge: 'OAuth 2.1', renderLogo: (c) => <ChatGptLogo className={c} /> },
  { id: 'grok', name: 'Grok / Grok Build', badge: 'Connectors / CLI', renderLogo: (c) => <GrokLogo className={c} /> },
  { id: 'antigravity', name: 'Antigravity / CLI', badge: 'API Key', renderLogo: (c) => <AntigravityLogo className={c} /> },
]

function MenuBreadcrumb({ parts }: { parts: string[] }) {
  return (
    <div className="flex flex-wrap items-center gap-1 pt-1">
      {parts.map((part, idx) => (
        <span key={part} className="inline-flex items-center gap-1">
          <span className="rounded-md border border-border/80 bg-muted/60 px-2 py-0.5 text-[11px] font-medium text-foreground">
            {part}
          </span>
          {idx < parts.length - 1 && <ChevronRight className="h-3 w-3 text-muted-foreground shrink-0" />}
        </span>
      ))}
    </div>
  )
}

function StepRow({
  num,
  title,
  children,
  isLast = false,
}: {
  num: number
  title: string
  children: React.ReactNode
  isLast?: boolean
}) {
  return (
    <div className="relative flex gap-3.5 min-w-0">
      <div className="flex flex-col items-center shrink-0">
        <span className="flex h-7 w-7 items-center justify-center rounded-full border border-amber-400/50 bg-amber-400/15 font-mono text-xs font-bold text-amber-300">
          {num}
        </span>
        {!isLast && <span className="my-1 w-px flex-1 bg-border/70" />}
      </div>
      <div className={cn('min-w-0 flex-1 space-y-1.5', !isLast && 'pb-5')}>
        <h3 className="text-sm font-bold text-foreground leading-snug">{title}</h3>
        <div className="text-xs text-muted-foreground leading-relaxed space-y-2">{children}</div>
      </div>
    </div>
  )
}

function VisualFlowMockup({
  client,
  endpoint,
  cliSnippet,
  grokCliCommand,
  onCopy,
}: {
  client: ClientTabId
  endpoint: string
  cliSnippet: string
  grokCliCommand: string
  onCopy: (value: string, label: string) => void
}) {
  if (client === 'antigravity') {
    return (
      <div className="rounded-xl border border-border/80 bg-background/90 overflow-hidden shadow-inner min-w-0">
        <div className="flex items-center justify-between gap-2 border-b border-border/70 bg-muted/40 px-3.5 py-2.5">
          <div className="flex items-center gap-2 min-w-0">
            <span className="flex items-center gap-1 shrink-0">
              <span className="h-2.5 w-2.5 rounded-full bg-red-500/70" />
              <span className="h-2.5 w-2.5 rounded-full bg-amber-400/70" />
              <span className="h-2.5 w-2.5 rounded-full bg-emerald-400/70" />
            </span>
            <span className="inline-flex items-center gap-1.5 text-[11px] font-mono text-muted-foreground truncate">
              <Terminal className="h-3.5 w-3.5 text-amber-400 shrink-0" />
              mcp_config.json / settings.json
            </span>
          </div>
          <Button
            size="sm"
            variant="outline"
            className="h-7 gap-1 px-2.5 text-[11px] shrink-0"
            onClick={() => onCopy(cliSnippet, 'MCP JSON config')}
          >
            <Copy className="h-3 w-3" /> Copy
          </Button>
        </div>

        <div className="p-4 space-y-4">
          <div className="flex flex-wrap items-center gap-2 text-[11px]">
            <span className="inline-flex items-center gap-1.5 rounded-md border border-border/70 bg-muted/40 px-2 py-1 font-medium text-foreground">
              <AntigravityLogo className="h-3.5 w-3.5" /> Google Antigravity
            </span>
            <span className="inline-flex items-center gap-1.5 rounded-md border border-border/70 bg-muted/40 px-2 py-1 font-medium text-foreground">
              <GeminiLogo className="h-3.5 w-3.5" /> Gemini CLI
            </span>
          </div>

          <pre className="overflow-x-auto rounded-lg border border-border/70 bg-muted/35 p-3 font-mono text-[11px] leading-relaxed text-emerald-300">
            {cliSnippet}
          </pre>

          <div className="flex items-center justify-center">
            <span className="flex h-6 w-6 items-center justify-center rounded-full border border-emerald-500/40 bg-emerald-500/10 text-emerald-400">
              <ArrowDown className="h-3.5 w-3.5" />
            </span>
          </div>

          <div className="rounded-lg border border-emerald-500/35 bg-emerald-500/[0.07] p-3 flex flex-wrap items-center justify-between gap-2 text-xs">
            <div className="flex items-center gap-2 min-w-0">
              <span className="h-2 w-2 rounded-full bg-emerald-400 shrink-0" />
              <span className="font-semibold text-foreground">picklypro-vip connected</span>
            </div>
            <Badge className="border border-emerald-500/40 bg-emerald-500/15 text-emerald-300 text-[10px]">
              Bearer Auth · 6 Feeds Ready
            </Badge>
          </div>
        </div>
      </div>
    )
  }

  if (client === 'grok') {
    return (
      <div className="rounded-xl border border-border/80 bg-background/90 overflow-hidden shadow-inner min-w-0">
        <div className="flex items-center justify-between gap-2 border-b border-border/70 bg-muted/40 px-3.5 py-2.5">
          <div className="flex items-center gap-2 min-w-0">
            <span className="flex items-center gap-1 shrink-0">
              <span className="h-2.5 w-2.5 rounded-full bg-red-500/70" />
              <span className="h-2.5 w-2.5 rounded-full bg-amber-400/70" />
              <span className="h-2.5 w-2.5 rounded-full bg-emerald-400/70" />
            </span>
            <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-foreground truncate">
              <GrokLogo className="h-4 w-4" />
              <span className="truncate">Grok · Connectors &amp; Grok Build</span>
            </span>
          </div>
          <span className="font-mono text-[10px] text-muted-foreground shrink-0 hidden sm:inline">
            grok.com/connectors
          </span>
        </div>

        <div className="p-4 space-y-3">
          {/* Web Connector panel */}
          <div className="rounded-lg border border-border/80 bg-card/90 p-3.5 space-y-2.5">
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-bold text-foreground">Bring Your Own MCP (Grok Web)</span>
              <Badge variant="outline" className="text-[10px] border-amber-400/35 text-amber-300">
                Web App
              </Badge>
            </div>
            <div className="flex items-center gap-2 rounded-md border border-emerald-500/40 bg-background/80 px-2.5 py-1.5 font-mono text-[11px] text-emerald-300 min-w-0">
              <span className="truncate flex-1">{endpoint}</span>
              <Check className="h-3.5 w-3.5 text-emerald-400 shrink-0" />
            </div>
          </div>

          {/* Grok Build CLI command */}
          <div className="rounded-lg border border-border/80 bg-card/90 p-3.5 space-y-2">
            <div className="flex items-center justify-between gap-2">
              <span className="inline-flex items-center gap-1.5 text-xs font-bold text-foreground">
                <Terminal className="h-3.5 w-3.5 text-amber-400 shrink-0" /> Grok Build Terminal / Desktop
              </span>
              <Button
                size="sm"
                variant="outline"
                className="h-6 gap-1 px-2 text-[10px] shrink-0"
                onClick={() => onCopy(grokCliCommand, 'Grok Build CLI command')}
              >
                <Copy className="h-3 w-3" /> Copy
              </Button>
            </div>
            <pre className="overflow-x-auto rounded-md border border-border/70 bg-muted/40 p-2.5 font-mono text-[10px] leading-relaxed text-amber-300">
              {grokCliCommand}
            </pre>
          </div>

          <div className="flex items-center justify-center">
            <span className="flex h-6 w-6 items-center justify-center rounded-full border border-emerald-500/40 bg-emerald-500/10 text-emerald-400">
              <ArrowDown className="h-3.5 w-3.5" />
            </span>
          </div>

          <div className="rounded-lg border border-emerald-500/35 bg-emerald-500/[0.07] p-3 space-y-1.5">
            <div className="flex items-center justify-between gap-2">
              <span className="inline-flex items-center gap-1.5 text-xs font-bold text-emerald-300">
                <span className="h-2 w-2 rounded-full bg-emerald-400" />
                PicklyPro VIP active in Grok &amp; Grok Build
              </span>
              <MessageSquare className="h-3.5 w-3.5 text-emerald-400 shrink-0" />
            </div>
            <p className="text-[11px] text-muted-foreground leading-relaxed">
              Cross-checked today Grade A picks with live X &amp; web injury updates. 2 strong PLAY picks ready.
            </p>
          </div>
        </div>
      </div>
    )
  }

  const meta = {
    gemini: {
      domain: 'gemini.google.com',
      logo: <GeminiLogo className="h-4 w-4" />,
      windowTitle: 'Gemini · Connected Apps',
      dialogTitle: 'Add a custom app',
      fieldLabel: 'App / Remote MCP URL',
      ctaLabel: 'Connect with OAuth 2.1',
      connectedLabel: 'PicklyPro VIP connected in Gemini',
      chatPreview: '3 Grade A plays checked against live injury reports. Best edge: Hockey @ 1.62.',
    },
    claude: {
      domain: 'claude.ai',
      logo: <ClaudeLogo className="h-4 w-4" />,
      windowTitle: 'Claude · Settings / Connectors',
      dialogTitle: 'Add custom connector',
      fieldLabel: 'Remote MCP Server URL',
      ctaLabel: 'Add & Sign In',
      connectedLabel: 'PicklyPro VIP enabled in Claude',
      chatPreview: 'Pulled today Grade A TOP + Totals. 2 plays confirmed with clean lineups.',
    },
    chatgpt: {
      domain: 'chatgpt.com',
      logo: <ChatGptLogo className="h-4 w-4" />,
      windowTitle: 'ChatGPT · Apps & Connectors',
      dialogTitle: 'New custom MCP connector',
      fieldLabel: 'Server Endpoint URL (OAuth)',
      ctaLabel: 'Create & Authorize',
      connectedLabel: 'PicklyPro VIP active in ChatGPT',
      chatPreview: 'Checked 6 Grade A candidates and Pinnacle movement. Top 2 PLAY picks ready.',
    },
  }[client]

  return (
    <div className="rounded-xl border border-border/80 bg-background/90 overflow-hidden shadow-inner min-w-0">
      <div className="flex items-center justify-between gap-2 border-b border-border/70 bg-muted/40 px-3.5 py-2.5">
        <div className="flex items-center gap-2 min-w-0">
          <span className="flex items-center gap-1 shrink-0">
            <span className="h-2.5 w-2.5 rounded-full bg-red-500/70" />
            <span className="h-2.5 w-2.5 rounded-full bg-amber-400/70" />
            <span className="h-2.5 w-2.5 rounded-full bg-emerald-400/70" />
          </span>
          <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-foreground truncate">
            {meta.logo}
            <span className="truncate">{meta.windowTitle}</span>
          </span>
        </div>
        <span className="font-mono text-[10px] text-muted-foreground shrink-0 hidden sm:inline">
          {meta.domain}
        </span>
      </div>

      <div className="p-4 space-y-3">
        <div className="rounded-lg border border-border/80 bg-card/90 p-3.5 space-y-2.5">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-bold text-foreground">{meta.dialogTitle}</span>
            <Badge variant="outline" className="text-[10px] border-amber-400/35 text-amber-300">
              Step 1-2
            </Badge>
          </div>
          <div className="space-y-1">
            <span className="text-[10px] uppercase tracking-wider text-muted-foreground">{meta.fieldLabel}</span>
            <div className="flex items-center gap-2 rounded-md border border-emerald-500/40 bg-background/80 px-2.5 py-1.5 font-mono text-[11px] text-emerald-300 min-w-0">
              <span className="truncate flex-1">{endpoint}</span>
              <Check className="h-3.5 w-3.5 text-emerald-400 shrink-0" />
            </div>
          </div>
          <div className="flex items-center justify-between gap-2 pt-0.5">
            <span className="text-[10px] text-muted-foreground">Auth: OAuth 2.1 (auto-detected)</span>
            <span className="inline-flex items-center gap-1 rounded-md bg-amber-400 px-2.5 py-1 text-[11px] font-bold text-slate-950">
              {meta.ctaLabel}
            </span>
          </div>
        </div>

        <div className="flex items-center justify-center">
          <span className="flex h-6 w-6 items-center justify-center rounded-full border border-amber-400/40 bg-amber-400/10 text-amber-300">
            <ArrowDown className="h-3.5 w-3.5" />
          </span>
        </div>

        <div className="rounded-lg border border-amber-400/35 bg-amber-400/[0.06] p-3 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 min-w-0">
            <ShieldCheck className="h-4 w-4 text-amber-300 shrink-0" />
            <div className="min-w-0">
              <p className="text-xs font-bold text-foreground">PicklyPro OAuth Sign-In</p>
              <p className="text-[11px] text-muted-foreground">Verifies active VIP Monthly automatically</p>
            </div>
          </div>
          <span className="rounded-md border border-emerald-500/40 bg-emerald-500/15 px-2 py-0.5 text-[10px] font-bold text-emerald-300">
            Approve
          </span>
        </div>

        <div className="flex items-center justify-center">
          <span className="flex h-6 w-6 items-center justify-center rounded-full border border-emerald-500/40 bg-emerald-500/10 text-emerald-400">
            <ArrowDown className="h-3.5 w-3.5" />
          </span>
        </div>

        <div className="rounded-lg border border-emerald-500/35 bg-emerald-500/[0.07] p-3 space-y-1.5">
          <div className="flex items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 text-xs font-bold text-emerald-300">
              <span className="h-2 w-2 rounded-full bg-emerald-400" />
              {meta.connectedLabel}
            </span>
            <MessageSquare className="h-3.5 w-3.5 text-emerald-400 shrink-0" />
          </div>
          <p className="text-[11px] text-muted-foreground leading-relaxed">{meta.chatPreview}</p>
        </div>
      </div>
    </div>
  )
}

export function AiMcpSetupGuide({
  endpoint,
  cliSnippet,
  freshToken,
  hasVipAccess,
  holidayActive,
  checkoutLoading,
  selectedClient,
  onSelectClient,
  onCopy,
  onUpgrade,
}: AiMcpSetupGuideProps) {
  const grokCliCommand = `grok mcp add --transport http picklypro-vip ${endpoint} --header "Authorization: Bearer ${freshToken || 'YOUR_VIP_MCP_KEY'}"`

  return (
    <Card id="mcp-setup-guide" className="p-5 sm:p-6 space-y-5 border-border/85 bg-card/90 min-w-0 scroll-mt-20">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1 min-w-0">
          <div className="inline-flex items-center gap-1.5 text-xs font-semibold text-amber-300">
            <Sparkles className="h-3.5 w-3.5 shrink-0" /> Visual Setup Guide · 30 Seconds
          </div>
          <h2 className="text-lg sm:text-xl font-extrabold tracking-tight text-foreground">
            How to Connect PicklyPro to Your AI Client
          </h2>
          <p className="text-xs sm:text-sm text-muted-foreground">
            Choose your AI app below to see the exact menu path, connection flow, and starter prompt.
          </p>
        </div>
        <div className="flex items-center gap-2 rounded-lg border border-border/80 bg-muted/35 px-3 py-1.5 font-mono text-xs min-w-0 max-w-full">
          <span className="truncate text-emerald-400">{endpoint}</span>
          <Button
            size="sm"
            variant="ghost"
            className="h-6 px-1.5 shrink-0"
            onClick={() => onCopy(endpoint, 'MCP Endpoint URL')}
            title="Copy MCP URL"
          >
            <Copy className="h-3.5 w-3.5" />
          </Button>
        </div>
      </div>

      {/* 5 Client Selector Tabs with Official Brand Logos */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-2">
        {GUIDE_TABS.map((tab) => {
          const active = selectedClient === tab.id
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => onSelectClient(tab.id)}
              className={cn(
                'flex items-center gap-2.5 rounded-xl border p-3 text-left transition-all min-w-0',
                active
                  ? 'border-amber-400/60 bg-amber-400/12 shadow-sm'
                  : 'border-border/80 bg-background/60 hover:border-emerald-500/40 hover:bg-muted/40',
              )}
            >
              <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-border/70 bg-background/90">
                {tab.renderLogo('h-4 w-4')}
              </span>
              <span className="min-w-0 flex-1">
                <span className={cn('block truncate text-xs font-bold', active ? 'text-foreground' : 'text-foreground/85')}>
                  {tab.name}
                </span>
                <span className={cn('block truncate text-[10px] font-medium', active ? 'text-amber-300' : 'text-muted-foreground')}>
                  {tab.badge}
                </span>
              </span>
            </button>
          )
        })}
      </div>

      {/* 2-Column Graphical Walkthrough */}
      <div className="grid gap-6 lg:grid-cols-12 lg:items-start pt-1">
        <div className="lg:col-span-6 min-w-0">
          {selectedClient === 'gemini' && (
            <div>
              <StepRow num={1} title="Open Connected Apps in Google Gemini">
                <p>Open <strong className="text-foreground">gemini.google.com</strong> on desktop and navigate to:</p>
                <MenuBreadcrumb parts={['Settings & help', 'Connected Apps', 'Add a custom app']} />
              </StepRow>
              <StepRow num={2} title="Paste the PicklyPro VIP MCP URL">
                <p>Enter this remote server address when Gemini asks for the app URL:</p>
                <div className="flex items-center gap-2 rounded-lg border border-border/80 bg-muted/40 px-2.5 py-1.5 font-mono text-xs min-w-0">
                  <span className="break-all flex-1 text-amber-300">{endpoint}</span>
                  <Button size="sm" variant="ghost" className="h-7 px-2 shrink-0" onClick={() => onCopy(endpoint, 'MCP Endpoint URL')}>
                    <Copy className="h-3.5 w-3.5" />
                  </Button>
                </div>
              </StepRow>
              <StepRow num={3} title="Sign in with PicklyPro OAuth 2.1">
                <p>Click <strong className="text-foreground">Approve</strong> on the PicklyPro consent screen. Your active VIP Monthly status is verified automatically with zero manual keys.</p>
              </StepRow>
              <StepRow num={4} title="Ask Gemini to scan today's Grade A picks" isLast>
                <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/[0.06] p-2.5 space-y-2">
                  <p className="text-xs italic text-foreground/90">&ldquo;{EXAMPLE_PROMPT}&rdquo;</p>
                  <Button size="sm" variant="outline" className="h-7 gap-1.5 text-[11px]" onClick={() => onCopy(EXAMPLE_PROMPT, 'example prompt')}>
                    <Copy className="h-3 w-3" /> Copy Starter Prompt
                  </Button>
                </div>
              </StepRow>
            </div>
          )}

          {selectedClient === 'claude' && (
            <div>
              <StepRow num={1} title="Open Connectors in Claude">
                <p>Open <strong className="text-foreground">claude.ai</strong> (or Claude Desktop) and go to:</p>
                <MenuBreadcrumb parts={['Settings', 'Connectors', 'Add custom connector']} />
              </StepRow>
              <StepRow num={2} title="Add PicklyPro VIP as a Remote MCP Server">
                <p>Set Name to <strong className="text-foreground">PicklyPro VIP</strong> and paste the server URL:</p>
                <div className="flex items-center gap-2 rounded-lg border border-border/80 bg-muted/40 px-2.5 py-1.5 font-mono text-xs min-w-0">
                  <span className="break-all flex-1 text-amber-300">{endpoint}</span>
                  <Button size="sm" variant="ghost" className="h-7 px-2 shrink-0" onClick={() => onCopy(endpoint, 'MCP Endpoint URL')}>
                    <Copy className="h-3.5 w-3.5" />
                  </Button>
                </div>
              </StepRow>
              <StepRow num={3} title="Authorize via OAuth 2.1">
                <p>Claude opens the PicklyPro sign-in screen automatically. Approve access to unlock all 6 live PicklyPro data feeds inside any Claude chat.</p>
              </StepRow>
              <StepRow num={4} title="Start analyzing live slates in Claude" isLast>
                <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/[0.06] p-2.5 space-y-2">
                  <p className="text-xs italic text-foreground/90">&ldquo;{EXAMPLE_PROMPT}&rdquo;</p>
                  <Button size="sm" variant="outline" className="h-7 gap-1.5 text-[11px]" onClick={() => onCopy(EXAMPLE_PROMPT, 'example prompt')}>
                    <Copy className="h-3 w-3" /> Copy Starter Prompt
                  </Button>
                </div>
              </StepRow>
            </div>
          )}

          {selectedClient === 'chatgpt' && (
            <div>
              <StepRow num={1} title="Open Apps & Connectors in ChatGPT">
                <p>Open <strong className="text-foreground">chatgpt.com</strong> on desktop and navigate to:</p>
                <MenuBreadcrumb parts={['Settings', 'Apps & Connectors', 'Custom MCP']} />
              </StepRow>
              <StepRow num={2} title="Enter the PicklyPro VIP Endpoint">
                <p>Paste the endpoint URL below and leave authentication set to <strong className="text-foreground">OAuth</strong>:</p>
                <div className="flex items-center gap-2 rounded-lg border border-border/80 bg-muted/40 px-2.5 py-1.5 font-mono text-xs min-w-0">
                  <span className="break-all flex-1 text-amber-300">{endpoint}</span>
                  <Button size="sm" variant="ghost" className="h-7 px-2 shrink-0" onClick={() => onCopy(endpoint, 'MCP Endpoint URL')}>
                    <Copy className="h-3.5 w-3.5" />
                  </Button>
                </div>
              </StepRow>
              <StepRow num={3} title="Complete PicklyPro OAuth Login">
                <p>Sign in with your PicklyPro VIP account and click <strong className="text-foreground">Approve</strong>. Access stays active while your VIP Monthly plan is active.</p>
              </StepRow>
              <StepRow num={4} title="Run live web + Grade A verification" isLast>
                <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/[0.06] p-2.5 space-y-2">
                  <p className="text-xs italic text-foreground/90">&ldquo;{EXAMPLE_PROMPT}&rdquo;</p>
                  <Button size="sm" variant="outline" className="h-7 gap-1.5 text-[11px]" onClick={() => onCopy(EXAMPLE_PROMPT, 'example prompt')}>
                    <Copy className="h-3 w-3" /> Copy Starter Prompt
                  </Button>
                </div>
              </StepRow>
            </div>
          )}

          {selectedClient === 'grok' && (
            <div>
              <StepRow num={1} title="Open Grok Connectors or Grok Build">
                <p>On the web go to <strong className="text-foreground">grok.com/connectors</strong>, or open <strong className="text-foreground">Grok Build</strong> (Desktop / Terminal UI):</p>
                <MenuBreadcrumb parts={['grok.com/connectors', 'Add a custom connector']} />
              </StepRow>
              <StepRow num={2} title="Paste the VIP URL or run 1-line Grok Build CLI">
                <p>In Grok Web, paste <code className="font-mono text-amber-300 break-all">{endpoint}</code>. In Grok Build, run the command shown on the right (with your Bearer key).</p>
              </StepRow>
              <StepRow num={3} title="Approve PicklyPro OAuth or Bearer Auth">
                <p>Your active VIP Monthly subscription is checked live on every tool call. Access stops automatically if VIP ends or keys are revoked.</p>
              </StepRow>
              <StepRow num={4} title="Cross-check live X & web news with Grade A picks" isLast>
                <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/[0.06] p-2.5 space-y-2">
                  <p className="text-xs italic text-foreground/90">&ldquo;{EXAMPLE_PROMPT}&rdquo;</p>
                  <Button size="sm" variant="outline" className="h-7 gap-1.5 text-[11px]" onClick={() => onCopy(EXAMPLE_PROMPT, 'example prompt')}>
                    <Copy className="h-3 w-3" /> Copy Starter Prompt
                  </Button>
                </div>
              </StepRow>
            </div>
          )}

          {selectedClient === 'antigravity' && (
            <div>
              <StepRow num={1} title="Generate your personal VIP Bearer key">
                <p>Click <strong className="text-foreground">Generate Key</strong> in your VIP panel above to create a revocable personal key (<code className="font-mono text-amber-300">pp_vip_...</code>).</p>
              </StepRow>
              <StepRow num={2} title="Open your Antigravity or Gemini CLI MCP config">
                <p>Open the MCP settings file in your workspace or home directory:</p>
                <MenuBreadcrumb parts={['Antigravity / Gemini CLI', 'MCP Settings', 'mcp_config.json']} />
              </StepRow>
              <StepRow num={3} title="Paste the JSON block shown on the right">
                <p>Copy the ready-to-use JSON block with <strong className="text-foreground">Copy</strong> and save your config. Reload to activate all 6 feeds.</p>
              </StepRow>
              <StepRow num={4} title="Rotate or revoke anytime in 1 click" isLast>
                <p>Every request verifies your live VIP subscription status and respects per-user rate limits (60/hr, 300/day).</p>
              </StepRow>
            </div>
          )}
        </div>

        <div className="lg:col-span-6 min-w-0">
          <VisualFlowMockup
            client={selectedClient}
            endpoint={endpoint}
            cliSnippet={cliSnippet}
            grokCliCommand={grokCliCommand}
            onCopy={onCopy}
          />
        </div>
      </div>

      {!hasVipAccess && (
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 rounded-xl border border-amber-400/35 bg-amber-400/[0.07] p-4">
          <div className="space-y-0.5 min-w-0">
            <p className="text-sm font-bold text-foreground">Ready to connect your own AI assistant?</p>
            <p className="text-xs text-muted-foreground">
              VIP Monthly unlocks OAuth 2.1 login and personal API keys immediately after checkout.
            </p>
          </div>
          <Button
            onClick={onUpgrade}
            disabled={checkoutLoading}
            className="w-full sm:w-auto shrink-0 gap-2 rounded-xl bg-gradient-to-r from-amber-400 via-amber-300 to-yellow-400 font-bold text-slate-950 hover:brightness-105"
          >
            {checkoutLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Crown className="h-4 w-4 shrink-0" />}
            <span>{holidayActive ? 'Unlock VIP AI ($20 1st mo)' : 'Unlock VIP AI ($39.99/mo)'}</span>
            <ArrowRight className="h-4 w-4 shrink-0" />
          </Button>
        </div>
      )}
    </Card>
  )
}
