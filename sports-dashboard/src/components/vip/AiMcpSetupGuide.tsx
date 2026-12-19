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

export type ClientTabId = 'gemini' | 'claude' | 'chatgpt' | 'cli'

export function GeminiLogo({ className = 'h-4 w-4' }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" className={className} aria-hidden="true">
      <defs>
        <linearGradient id="pp-gemini-grad" x1="2" y1="2" x2="22" y2="22" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#4285F4" />
          <stop offset="55%" stopColor="#34A853" />
          <stop offset="100%" stopColor="#10B981" />
        </linearGradient>
      </defs>
      <path
        d="M12 2C12 7.52 16.48 12 22 12C16.48 12 12 16.48 12 22C12 16.48 7.52 12 2 12C7.52 12 12 7.52 12 2Z"
        fill="url(#pp-gemini-grad)"
      />
    </svg>
  )
}

export function ClaudeLogo({ className = 'h-4 w-4' }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" className={className} aria-hidden="true">
      <g stroke="#D97757" strokeWidth="2.1" strokeLinecap="round">
        <line x1="12" y1="3" x2="12" y2="21" />
        <line x1="3" y1="12" x2="21" y2="12" />
        <line x1="5.6" y1="5.6" x2="18.4" y2="18.4" />
        <line x1="18.4" y1="5.6" x2="5.6" y2="18.4" />
      </g>
      <circle cx="12" cy="12" r="2.6" fill="#D97757" />
    </svg>
  )
}

export function ChatGptLogo({ className = 'h-4 w-4' }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" className={className} aria-hidden="true">
      <g stroke="#10A37F" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round">
        <path d="M12 3.5a4.2 4.2 0 0 1 3.8 2.4l2.7 4.7a4.2 4.2 0 0 1-1.5 5.7l-1.4.8" />
        <path d="M19.3 8.1a4.2 4.2 0 0 1 0 4.5l-2.7 4.7a4.2 4.2 0 0 1-5.7 1.5l-1.4-.8" />
        <path d="M18.6 16.2a4.2 4.2 0 0 1-3.8 2.3H9.4a4.2 4.2 0 0 1-4.2-4.2v-1.6" />
        <path d="M12 20.5a4.2 4.2 0 0 1-3.8-2.4l-2.7-4.7a4.2 4.2 0 0 1 1.5-5.7l1.4-.8" />
        <path d="M4.7 15.9a4.2 4.2 0 0 1 0-4.5l2.7-4.7a4.2 4.2 0 0 1 5.7-1.5l1.4.8" />
        <path d="M5.4 7.8a4.2 4.2 0 0 1 3.8-2.3h5.4a4.2 4.2 0 0 1 4.2 4.2v1.6" />
      </g>
    </svg>
  )
}

export function CursorLogo({ className = 'h-4 w-4' }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" className={className} aria-hidden="true">
      <path d="M12 2.5L20.2 7.25V16.75L12 21.5L3.8 16.75V7.25L12 2.5Z" stroke="#E2E8F0" strokeWidth="1.6" />
      <path d="M12 2.5V12L20.2 7.25" fill="#E2E8F0" fillOpacity="0.22" />
      <path d="M12 12L20.2 7.25V16.75L12 21.5V12Z" fill="#34D399" fillOpacity="0.35" />
      <path d="M12 12L3.8 7.25L12 2.5V12Z" fill="#F8FAFC" fillOpacity="0.65" />
      <path d="M12 12L3.8 16.75V7.25L12 12Z" fill="#94A3B8" fillOpacity="0.35" />
    </svg>
  )
}

export function AntigravityCliLogo({ className = 'h-4 w-4' }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" className={className} aria-hidden="true">
      <rect x="2.5" y="4" width="19" height="16" rx="3.5" stroke="#FBBF24" strokeWidth="1.7" fill="#FBBF24" fillOpacity="0.1" />
      <path d="M7 9.5L10.2 12L7 14.5" stroke="#34D399" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" />
      <line x1="12.5" y1="14.5" x2="17" y2="14.5" stroke="#FBBF24" strokeWidth="1.9" strokeLinecap="round" />
    </svg>
  )
}

const CLIENT_STRIP_ITEMS: {
  id: ClientTabId
  label: string
  authLabel: string
  renderLogo: (className?: string) => React.ReactNode
}[] = [
  { id: 'gemini', label: 'Google Gemini', authLabel: 'OAuth 2.1', renderLogo: (c) => <GeminiLogo className={c} /> },
  { id: 'claude', label: 'Claude', authLabel: 'OAuth 2.1', renderLogo: (c) => <ClaudeLogo className={c} /> },
  { id: 'chatgpt', label: 'ChatGPT', authLabel: 'OAuth 2.1', renderLogo: (c) => <ChatGptLogo className={c} /> },
  { id: 'cli', label: 'Cursor', authLabel: 'API Key', renderLogo: (c) => <CursorLogo className={c} /> },
  { id: 'cli', label: 'Antigravity / CLI', authLabel: 'API Key', renderLogo: (c) => <AntigravityCliLogo className={c} /> },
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
              key={item.label}
              type="button"
              onClick={() => onSelect(item.id)}
              className={cn(
                'inline-flex items-center gap-2 rounded-lg border px-2.5 py-1.5 text-xs font-semibold transition-colors',
                isSelected
                  ? 'border-amber-400/50 bg-amber-400/10 text-foreground'
                  : 'border-border/80 bg-background/70 text-muted-foreground hover:border-emerald-500/40 hover:text-foreground',
              )}
            >
              {item.renderLogo('h-4 w-4 shrink-0')}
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
  { id: 'cli', name: 'Cursor / Antigravity / CLI', badge: 'API Key', renderLogo: (c) => <CursorLogo className={c} /> },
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
  onCopy,
}: {
  client: ClientTabId
  endpoint: string
  cliSnippet: string
  onCopy: (value: string, label: string) => void
}) {
  if (client === 'cli') {
    return (
      <div className="rounded-xl border border-border/80 bg-background/90 overflow-hidden shadow-inner min-w-0">
        <div className="flex items-center justify-between gap-2 border-b border-border/70 bg-muted/40 px-3.5 py-2.5">
          <div className="flex items-center gap-2 min-w-0">
            <span className="flex items-center gap-1">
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
              <CursorLogo className="h-3.5 w-3.5" /> Cursor
            </span>
            <span className="inline-flex items-center gap-1.5 rounded-md border border-border/70 bg-muted/40 px-2 py-1 font-medium text-foreground">
              <AntigravityCliLogo className="h-3.5 w-3.5" /> Antigravity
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

  const meta = {
    gemini: {
      domain: 'gemini.google.com',
      logo: <GeminiLogo className="h-4 w-4 shrink-0" />,
      windowTitle: 'Gemini · Connected Apps',
      dialogTitle: 'Add a custom app',
      fieldLabel: 'App / Remote MCP URL',
      ctaLabel: 'Connect with OAuth 2.1',
      connectedLabel: 'PicklyPro VIP connected in Gemini',
      chatPreview: '3 Grade A plays checked against live injury reports. Best edge: Hockey @ 1.62.',
    },
    claude: {
      domain: 'claude.ai',
      logo: <ClaudeLogo className="h-4 w-4 shrink-0" />,
      windowTitle: 'Claude · Settings / Connectors',
      dialogTitle: 'Add custom connector',
      fieldLabel: 'Remote MCP Server URL',
      ctaLabel: 'Add & Sign In',
      connectedLabel: 'PicklyPro VIP enabled in Claude',
      chatPreview: 'Pulled today Grade A TOP + Totals. 2 plays confirmed with clean lineups.',
    },
    chatgpt: {
      domain: 'chatgpt.com',
      logo: <ChatGptLogo className="h-4 w-4 shrink-0" />,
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
      {/* Window chrome */}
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

      {/* Visual flow body */}
      <div className="p-4 space-y-3">
        {/* Step A: Client modal mockup */}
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

        {/* Arrow connector */}
        <div className="flex items-center justify-center">
          <span className="flex h-6 w-6 items-center justify-center rounded-full border border-amber-400/40 bg-amber-400/10 text-amber-300">
            <ArrowDown className="h-3.5 w-3.5" />
          </span>
        </div>

        {/* Step B: PicklyPro OAuth approval screen */}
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

        {/* Arrow connector */}
        <div className="flex items-center justify-center">
          <span className="flex h-6 w-6 items-center justify-center rounded-full border border-emerald-500/40 bg-emerald-500/10 text-emerald-400">
            <ArrowDown className="h-3.5 w-3.5" />
          </span>
        </div>

        {/* Step C: Connected live chat preview */}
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
  hasVipAccess,
  holidayActive,
  checkoutLoading,
  selectedClient,
  onSelectClient,
  onCopy,
  onUpgrade,
}: AiMcpSetupGuideProps) {
  return (
    <Card id="mcp-setup-guide" className="p-5 sm:p-6 space-y-5 border-border/85 bg-card/90 min-w-0 scroll-mt-20">
      {/* Section Heading */}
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

      {/* Client Selector Tabs with Brand Logos */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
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
                <span className={cn('block text-[10px] font-medium', active ? 'text-amber-300' : 'text-muted-foreground')}>
                  {tab.badge}
                </span>
              </span>
            </button>
          )
        })}
      </div>

      {/* 2-Column Graphical Walkthrough */}
      <div className="grid gap-6 lg:grid-cols-12 lg:items-start pt-1">
        {/* Left: Numbered Step-by-Step Instructions */}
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

          {selectedClient === 'cli' && (
            <div>
              <StepRow num={1} title="Generate your personal VIP Bearer key">
                <p>Click <strong className="text-foreground">Generate Key</strong> in your VIP panel above to create a revocable personal key (<code className="font-mono text-amber-300">pp_vip_...</code>).</p>
              </StepRow>
              <StepRow num={2} title="Open your AI editor or CLI MCP config">
                <p>Open the MCP settings file in your tool:</p>
                <MenuBreadcrumb parts={['Cursor / Antigravity / Gemini CLI', 'MCP Settings', 'mcp_config.json']} />
              </StepRow>
              <StepRow num={3} title="Paste the JSON block shown on the right">
                <p>Copy the ready-to-use JSON block with <strong className="text-foreground">Copy</strong> and save your config. Reload your client to activate all 6 feeds.</p>
              </StepRow>
              <StepRow num={4} title="Rotate or revoke anytime in 1 click" isLast>
                <p>Every request checks your live VIP subscription status and respects per-user rate limits (60/hr, 300/day).</p>
              </StepRow>
            </div>
          )}
        </div>

        {/* Right: Graphical App Mockup Diagram */}
        <div className="lg:col-span-6 min-w-0">
          <VisualFlowMockup
            client={selectedClient}
            endpoint={endpoint}
            cliSnippet={cliSnippet}
            onCopy={onCopy}
          />
        </div>
      </div>

      {/* Conversion callout for non-VIP visitors */}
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
