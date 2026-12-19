'use client'

import { Suspense, useEffect, useState } from 'react'
import Link from 'next/link'
import { useSearchParams, useRouter } from 'next/navigation'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import {
  ArrowRight,
  Bot,
  Check,
  Copy,
  Crown,
  Globe,
  KeyRound,
  Loader2,
  Lock,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Terminal,
  Trash2,
} from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { cn } from '@/lib/utils'
import { AuthDialog } from '@/components/auth/AuthDialog'
import { useAuthStore } from '@/store/authStore'
import { useSubscription } from '@/hooks/useSubscription'
import { FESTIVE_HOLIDAY_ENABLED, HOLIDAY_PROMO, isHolidayPromoActive } from '@/lib/festive'
import * as api from '@/lib/api'

const VIP_TOOLS = [
  {
    title: 'Live Grade A TOP Slate',
    tag: 'TOP Picks',
    desc: 'Today and tomorrow unlocked Grade A picks with best bookmaker odds, Pinnacle line, minimum playable floor odds, suggested stake %, form, H2H, and lineup status.',
  },
  {
    title: 'Full Match Winner Board',
    tag: 'All 9 Sports',
    desc: 'Search and filter the full daily schedule across 9 sports by grade, sport, odds window, or team name to compare candidates side by side.',
  },
  {
    title: '360-Degree Match Dossier',
    tag: 'Match Dossier',
    desc: 'Complete pre-match breakdown combining Match Winner, TOP Picks, Totals/BTTS, and recent form so your AI can cross-check live web news.',
  },
  {
    title: 'Totals & BTTS Grade A',
    tag: 'Lines & Totals',
    desc: 'Unlocked Grade A Football Over/Under, BTTS YES, and Tennis Sets O/U picks with exact bookmaker lines, edge %, and 10-match hit tables.',
  },
  {
    title: 'Smart Money & Consensus',
    tag: 'Smart Money',
    desc: 'Live 3-hour sharp dropping odds (>=10%) combined with Fan Favourites consensus overlap to spot real market movement early.',
  },
  {
    title: 'Verified ROI & CLV Guide',
    tag: 'Track Record',
    desc: 'Verified historical ROI, hit rate, and closing-line value by sport and market so your AI prioritizes the strongest proven edges.',
  },
]

const HOW_IT_WORKS = [
  {
    step: '01',
    title: 'Connect in 30 seconds',
    desc: 'Paste https://picklypro.com/mcp/vip in Gemini, Claude, or ChatGPT and sign in with OAuth 2.1, or copy a personal Bearer key for CLI.',
    icon: KeyRound,
  },
  {
    step: '02',
    title: 'Live Grade A + Web Verification',
    desc: 'Your own AI pulls unlocked PicklyPro Grade A picks and scans live web news for late injuries, starting goalies, lineups, and odds drift.',
    icon: Globe,
  },
  {
    step: '03',
    title: 'Strict Auto-Expiring VIP Access',
    desc: 'Per-user rate limits (60/hr), 1-click key kill switch, and automatic HTTP 403 lockout the moment a VIP subscription ends.',
    icon: ShieldCheck,
  },
]

function VipCheckoutSync({ onRefresh }: { onRefresh: () => void }) {
  const searchParams = useSearchParams()
  const router = useRouter()
  const queryClient = useQueryClient()

  useEffect(() => {
    if (searchParams.get('success')) {
      toast.success('VIP AI Monthly activated! Refreshing your MCP credentials...')
      const t = setTimeout(async () => {
        try {
          await api.getSubscriptionStatus(true)
          await api.getVipMcpStatus(true)
        } catch {
          // ignore
        }
        queryClient.invalidateQueries({ queryKey: ['subscription'] })
        queryClient.invalidateQueries({ queryKey: ['vip-mcp-status'] })
        onRefresh()
      }, 900)
      router.replace('/vip-mcp')
      return () => clearTimeout(t)
    }
  }, [searchParams, router, queryClient, onRefresh])

  return null
}

export default function VipMcpPage() {
  const user = useAuthStore((s) => s.user)
  const { isVip, isOwner, mcpAccess, refetch: refetchSub } = useSubscription()
  const [authOpen, setAuthOpen] = useState(false)
  const [checkoutLoading, setCheckoutLoading] = useState(false)
  const [keyLoading, setKeyLoading] = useState(false)
  const [revokeLoading, setRevokeLoading] = useState(false)
  const [promptLoading, setPromptLoading] = useState(false)
  const [freshToken, setFreshToken] = useState<string | null>(null)
  const [activeTab, setActiveTab] = useState<'gemini-web' | 'cli' | 'claude-chatgpt'>('gemini-web')

  const holidayActive = FESTIVE_HOLIDAY_ENABLED && isHolidayPromoActive()

  const { data: mcpStatus, refetch: refetchMcp } = useQuery({
    queryKey: ['vip-mcp-status', user?.id ?? 'anon'],
    queryFn: () => api.getVipMcpStatus(false),
    enabled: !!user,
    staleTime: 30_000,
    retry: 1,
  })

  const hasVipAccess = Boolean(mcpAccess || isVip || isOwner || mcpStatus?.mcpAccess)
  const endpoint = mcpStatus?.endpoint || 'https://picklypro.com/mcp/vip'

  const copyText = (value: string, label: string) => {
    try {
      void navigator.clipboard.writeText(value)
      toast.success(`Copied ${label}`)
    } catch {
      toast.info(value)
    }
  }

  const handleUpgradeVip = async () => {
    if (!user) {
      setAuthOpen(true)
      return
    }
    setCheckoutLoading(true)
    try {
      const promo = holidayActive ? HOLIDAY_PROMO.code : undefined
      const { url } = await api.createCheckoutSession(user.email ?? undefined, 'vip', promo)
      if (url) window.location.href = url
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Could not start VIP checkout')
    } finally {
      setCheckoutLoading(false)
    }
  }

  const handleGenerateKey = async () => {
    setKeyLoading(true)
    try {
      const res = await api.createVipMcpKey('Gemini / AI Client')
      setFreshToken(res.token)
      toast.success('Generated new VIP MCP key. Copy and store it now (shown only once).')
      void refetchMcp()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Failed to generate VIP MCP key')
    } finally {
      setKeyLoading(false)
    }
  }

  const handleRevokeAll = async () => {
    setRevokeLoading(true)
    try {
      await api.revokeVipMcpKeys()
      setFreshToken(null)
      toast.success('All VIP MCP keys and OAuth sessions revoked immediately.')
      void refetchMcp()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Failed to revoke tokens')
    } finally {
      setRevokeLoading(false)
    }
  }

  const handleCopyDeepCheckPrompt = async () => {
    setPromptLoading(true)
    try {
      const [top, totals] = await Promise.all([
        api.getTopPicks().catch(() => null),
        api.getTotalsBtts().catch(() => null),
      ])
      const todayTop = (top?.days || [])
        .slice(0, 2)
        .flatMap((d) =>
          (d.picks || [])
            .filter((p) => !p.selectionLocked && String(p.grade || '').toUpperCase() === 'A')
            .map((p) => ({ ...p, date: d.date })),
        )
        .slice(0, 12)
      const todayTotals = (totals?.days || [])
        .slice(0, 2)
        .flatMap((d) =>
          (d.picks || [])
            .filter((p) => !p.locked && String(p.grade || '').toUpperCase() === 'A')
            .map((p) => ({ ...p, date: d.date })),
        )
        .slice(0, 8)

      const lines = [
        'Act as a sharp quantitative sports betting analyst. Below are today unlocked PicklyPro VIP Grade A candidates.',
        'For EACH match, use live web search to check:',
        '1. Latest confirmed injuries, starting lineups, or starting goalies (last 24 hours).',
        '2. Rest/travel fatigue, back-to-back games, or weather conditions.',
        '3. Sharp bookmaker (Pinnacle) line movement vs our published odds and floorOdds.',
        'Then rank the top 2-4 PLAY candidates and flag any PASS traps with concise reasoning.',
        '',
        '=== TOP GRADE A PICKS ===',
        ...(todayTop.length
          ? todayTop.map(
              (p) =>
                `- [${p.date} ${p.time || ''}] ${p.sport} | ${p.match} -> PICK: ${p.pick} @ ${p.odds2 ?? p.odds} (best: ${p.bestOdds ?? 'n/a'}, floor: ${p.floorOdds ?? 'n/a'}, stake: ${p.stakePct ?? 1}%, signals: ${p.signals ?? 'n/a'})`,
            )
          : ['- No pending Grade A TOP picks available right now.']),
        '',
        '=== LINES & TOTALS GRADE A PICKS ===',
        ...(todayTotals.length
          ? todayTotals.map(
              (p) =>
                `- [${p.date}] ${p.sport} | ${p.home} vs ${p.away} -> ${p.pickLabel} @ ${p.odds} (edge: +${p.edgePct}%, model: ${p.modelPct}%, book: ${p.bookmaker})`,
            )
          : ['- No pending Grade A Totals picks available right now.']),
      ]
      copyText(lines.join('\n'), 'AI Deep-Check Prompt')
    } catch {
      toast.error('Could not build AI prompt right now.')
    } finally {
      setPromptLoading(false)
    }
  }

  const cliSnippet = JSON.stringify(
    {
      mcpServers: {
        'picklypro-vip': {
          httpUrl: endpoint,
          headers: {
            Authorization: `Bearer ${freshToken || 'YOUR_VIP_MCP_KEY'}`,
          },
        },
      },
    },
    null,
    2,
  )

  return (
    <div className="relative overflow-hidden">
      {/* Subtle emerald + warm gold atmospheric spotlight matching PicklyPro brand */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-x-0 top-0 h-[360px] bg-[radial-gradient(ellipse_70%_55%_at_50%_-10%,rgba(245,158,11,0.14),transparent_70%)]"
      />

      <div className="relative mx-auto max-w-6xl px-4 py-8 sm:py-10 space-y-8">
        <Suspense fallback={null}>
          <VipCheckoutSync
            onRefresh={() => {
              void refetchSub()
              void refetchMcp()
            }}
          />
        </Suspense>

        {/* Hero Section */}
        <div className="rounded-2xl border border-amber-400/35 bg-gradient-to-br from-amber-500/[0.09] via-card to-emerald-500/[0.07] p-5 sm:p-8 shadow-[0_0_55px_-22px_rgba(245,158,11,0.3)]">
          <div className="grid gap-6 lg:grid-cols-12 lg:items-center">
            <div className="space-y-4 lg:col-span-7 min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <Badge className="gap-1.5 border border-amber-400/40 bg-amber-400/15 text-amber-300">
                  <Crown className="h-3.5 w-3.5" /> PicklyPro VIP · Remote MCP Server
                </Badge>
                {hasVipAccess && (
                  <Badge className="gap-1.5 border border-emerald-500/40 bg-emerald-500/15 text-emerald-300">
                    <ShieldCheck className="h-3.5 w-3.5" /> {mcpStatus?.isOwner || isOwner ? 'Owner VIP Active' : 'VIP Monthly Active'}
                  </Badge>
                )}
              </div>

              <h1 className="text-2xl sm:text-4xl font-extrabold tracking-tight leading-[1.12]">
                Connect PicklyPro Grade A directly to{' '}
                <span className="bg-gradient-to-r from-emerald-400 via-teal-300 to-amber-300 bg-clip-text text-transparent">
                  Gemini, Claude &amp; ChatGPT
                </span>
              </h1>

              <p className="text-sm sm:text-base text-muted-foreground leading-relaxed">
                Stream today unlocked Grade A picks, Pinnacle lines, CLV, and 10-match O/U hit tables straight into your own AI assistant. Your AI runs live web search on late injuries, goalies, and lineups before you place a bet.
              </p>

              {!hasVipAccess && (
                <div className="flex flex-col sm:flex-row sm:flex-wrap items-stretch sm:items-center gap-2.5 pt-1">
                  <Button
                    size="lg"
                    onClick={handleUpgradeVip}
                    disabled={checkoutLoading}
                    className="w-full sm:w-auto gap-2 rounded-xl bg-gradient-to-r from-amber-400 via-amber-300 to-yellow-400 font-bold text-slate-950 shadow-lg shadow-amber-500/20 hover:brightness-105"
                  >
                    {checkoutLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Crown className="h-4 w-4 shrink-0" />}
                    <span>{holidayActive ? 'Unlock VIP AI ($20 1st mo)' : 'Unlock VIP AI ($39.99/mo)'}</span>
                    <ArrowRight className="h-4 w-4 shrink-0" />
                  </Button>
                  <Button asChild variant="outline" size="lg" className="w-full sm:w-auto">
                    <Link href="/pricing">Compare all plans</Link>
                  </Button>
                </div>
              )}
            </div>

            {/* Realistic PicklyPro Terminal AI Workflow Preview */}
            <div className="lg:col-span-5 min-w-0">
              <div className="rounded-xl border border-border/80 bg-background/85 p-4 space-y-3 shadow-inner">
                <div className="flex items-center justify-between border-b border-border/60 pb-2.5 text-[11px]">
                  <span className="inline-flex items-center gap-1.5 font-semibold text-foreground">
                    <Bot className="h-3.5 w-3.5 text-amber-400" /> Gemini / Claude + PicklyPro MCP
                  </span>
                  <span className="inline-flex items-center gap-1 font-mono text-[10px] text-emerald-400">
                    <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" /> /mcp/vip
                  </span>
                </div>

                <div className="rounded-lg border border-border/60 bg-muted/35 p-2.5 text-xs text-foreground/90">
                  &ldquo;Pull today Grade A Hockey picks, check late starting goalie &amp; injury news online, and tell me the strongest play.&rdquo;
                </div>

                <div className="flex items-center gap-1.5 rounded-md border border-emerald-500/25 bg-emerald-500/10 px-2.5 py-1.5 text-[11px] font-medium text-emerald-300">
                  <Sparkles className="h-3.5 w-3.5 shrink-0" />
                  <span className="truncate">PicklyPro VIP · Reading today&apos;s Grade A Hockey picks</span>
                </div>

                <div className="rounded-lg border border-amber-400/30 bg-amber-400/[0.06] p-3 space-y-1.5 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-bold text-amber-300">VERDICT: PLAY · 1.5% Kelly</span>
                    <span className="font-mono text-[10px] text-emerald-400">CLV +1.8%</span>
                  </div>
                  <p className="text-[11px] text-muted-foreground leading-relaxed">
                    Grade A favorite @ 1.62 (above 1.52 floor). Starting goalie confirmed 40 min ago, 0 top-line absences, Pinnacle steady.
                  </p>
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* 3-Step How It Works Strip */}
        <div className="grid gap-4 md:grid-cols-3">
          {HOW_IT_WORKS.map((item) => {
            const Icon = item.icon
            return (
              <Card key={item.step} className="p-5 space-y-2.5 border-border/80 bg-card/85">
                <div className="flex items-center justify-between">
                  <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-amber-400/15 text-amber-400">
                    <Icon className="h-4 w-4" />
                  </span>
                  <span className="font-mono text-xs font-bold text-muted-foreground">{item.step}</span>
                </div>
                <h2 className="text-sm font-bold text-foreground">{item.title}</h2>
                <p className="text-xs text-muted-foreground leading-relaxed">{item.desc}</p>
              </Card>
            )
          })}
        </div>

        {/* Authenticated VIP / Owner Control Panel */}
        {hasVipAccess ? (
          <div className="space-y-6">
            <div className="grid gap-4 md:grid-cols-2">
              <Card className="p-5 space-y-3 border-amber-400/35 min-w-0">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 className="text-sm font-bold flex items-center gap-2">
                    <Sparkles className="h-4 w-4 text-amber-400" /> VIP MCP Endpoint URL
                  </h2>
                  <Badge variant="outline" className="text-[10px] font-mono">Streamable HTTP · OAuth 2.1</Badge>
                </div>
                <div className="flex items-center gap-2 rounded-lg border bg-muted/40 px-3 py-2 font-mono text-xs min-w-0">
                  <span className="truncate flex-1 text-foreground">{endpoint}</span>
                  <Button size="sm" variant="ghost" className="h-7 px-2 shrink-0" onClick={() => copyText(endpoint, 'MCP Endpoint URL')}>
                    <Copy className="h-3.5 w-3.5" />
                  </Button>
                </div>
                <p className="text-xs text-muted-foreground">
                  Usage: <strong className="text-foreground">{mcpStatus?.rateLimit?.hourUsed ?? 0}/{mcpStatus?.rateLimit?.hourLimit ?? 60}</strong> calls/hr ·{' '}
                  <strong className="text-foreground">{mcpStatus?.rateLimit?.dayUsed ?? 0}/{mcpStatus?.rateLimit?.dayLimit ?? 300}</strong> calls/day.
                  Access locks automatically if VIP Monthly expires.
                </p>
              </Card>

              <Card className="p-5 space-y-3 border-emerald-500/35 min-w-0">
                <h2 className="text-sm font-bold flex items-center gap-2">
                  <Bot className="h-4 w-4 text-emerald-400" /> Quick Mobile Workflow ($0 API)
                </h2>
                <p className="text-xs text-muted-foreground leading-relaxed">
                  On your phone or without MCP configured? Copy today complete unlocked Grade A slate + verification prompt in 1 click and paste straight into Gemini chat.
                </p>
                <Button
                  onClick={handleCopyDeepCheckPrompt}
                  disabled={promptLoading}
                  className="w-full gap-2 bg-emerald-500 font-semibold text-slate-950 hover:bg-emerald-400"
                >
                  {promptLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Copy className="h-4 w-4 shrink-0" />}
                  <span>Copy AI Deep-Check Prompt</span>
                </Button>
              </Card>
            </div>

            {/* Personal Bearer Key Manager */}
            <Card className="p-5 space-y-4 min-w-0">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="min-w-0">
                  <h2 className="text-base font-bold flex items-center gap-2">
                    <KeyRound className="h-4 w-4 text-amber-400" /> Personal VIP MCP Key &amp; Session Control
                  </h2>
                  <p className="text-xs text-muted-foreground mt-0.5">
                    Use OAuth 2.1 in Gemini Web / Claude / ChatGPT, or generate a personal Bearer key for Gemini CLI, Antigravity, or Cursor.
                  </p>
                </div>
                <div className="flex flex-wrap gap-2">
                  <Button
                    size="sm"
                    onClick={handleGenerateKey}
                    disabled={keyLoading}
                    className="gap-1.5 bg-amber-400 font-bold text-slate-950 hover:bg-amber-300"
                  >
                    {keyLoading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
                    {mcpStatus?.activeKeys?.some((k) => k.token_kind === 'api_key') ? 'Regenerate Key' : 'Generate Key'}
                  </Button>
                  <Button size="sm" variant="destructive" onClick={handleRevokeAll} disabled={revokeLoading} className="gap-1.5">
                    {revokeLoading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Trash2 className="h-3.5 w-3.5" />}
                    Revoke All Tokens
                  </Button>
                </div>
              </div>

              {freshToken && (
                <div className="rounded-xl border border-amber-400/45 bg-amber-400/10 p-4 space-y-2 min-w-0">
                  <p className="text-xs font-bold text-amber-300 flex items-center gap-1.5">
                    <ShieldAlert className="h-4 w-4 shrink-0" /> Copy your new VIP MCP key now. For security, it will not be shown again.
                  </p>
                  <div className="flex items-center gap-2 rounded-lg border border-amber-400/30 bg-background/80 px-3 py-2 font-mono text-xs min-w-0">
                    <span className="truncate flex-1 select-all">{freshToken}</span>
                    <Button size="sm" variant="outline" className="h-7 gap-1 text-xs shrink-0" onClick={() => copyText(freshToken, 'VIP MCP key')}>
                      <Copy className="h-3 w-3" /> Copy
                    </Button>
                  </div>
                </div>
              )}

              {(mcpStatus?.activeKeys?.length ?? 0) > 0 && (
                <div className="divide-y divide-border/60 rounded-lg border">
                  {mcpStatus!.activeKeys.map((k, idx) => (
                    <div key={k.id || idx} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 text-xs">
                      <div className="flex flex-wrap items-center gap-2 min-w-0">
                        <Badge variant="secondary" className="font-mono text-[10px]">{k.token_kind || 'api_key'}</Badge>
                        <span className="font-mono text-foreground break-all">{k.token_prefix}...</span>
                        <span className="text-muted-foreground">{k.label}</span>
                      </div>
                      <span className="text-[11px] text-muted-foreground">
                        {k.last_used_at ? `Last used ${new Date(k.last_used_at).toLocaleString()}` : 'Not used yet'}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </Card>

            {/* Setup Instructions Tabs */}
            <Card className="p-5 space-y-4 min-w-0">
              <div className="flex flex-wrap items-center gap-2 border-b pb-3">
                {[
                  { id: 'gemini-web', label: 'Gemini Web (OAuth 2.1)' },
                  { id: 'cli', label: 'Gemini CLI / Antigravity / Cursor' },
                  { id: 'claude-chatgpt', label: 'Claude & ChatGPT' },
                ].map((t) => (
                  <button
                    key={t.id}
                    type="button"
                    onClick={() => setActiveTab(t.id as typeof activeTab)}
                    className={cn(
                      'rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors',
                      activeTab === t.id
                        ? 'bg-amber-400 text-slate-950'
                        : 'bg-muted/50 text-muted-foreground hover:text-foreground',
                    )}
                  >
                    {t.label}
                  </button>
                ))}
              </div>

              {activeTab === 'gemini-web' && (
                <ol className="list-decimal list-inside space-y-2 text-sm text-muted-foreground">
                  <li>Open <strong className="text-foreground">gemini.google.com</strong> on desktop and go to <strong className="text-foreground">Settings &amp; help -&gt; Connected Apps</strong>.</li>
                  <li>Click <strong className="text-foreground">Add a custom app</strong> and paste <code className="rounded bg-muted px-1.5 py-0.5 font-mono text-xs text-amber-300 break-all">{endpoint}</code>.</li>
                  <li>Complete the PicklyPro OAuth sign-in screen (verifies your active VIP Monthly or Owner status automatically).</li>
                  <li>Ask Gemini: <em className="text-foreground">&ldquo;Fetch today PicklyPro Grade A picks, search live web news for late injuries and lineups, and tell me which 3 matches are the strongest plays today.&rdquo;</em></li>
                </ol>
              )}

              {activeTab === 'cli' && (
                <div className="space-y-3 min-w-0">
                  <p className="text-xs text-muted-foreground flex items-center gap-1.5">
                    <Terminal className="h-3.5 w-3.5 text-amber-400 shrink-0" /> Add this block to your <code className="font-mono">settings.json</code> or MCP config:
                  </p>
                  <div className="relative min-w-0">
                    <pre className="overflow-x-auto rounded-lg border bg-muted/40 p-3 font-mono text-xs text-foreground">
                      {cliSnippet}
                    </pre>
                    <Button
                      size="sm"
                      variant="outline"
                      className="absolute right-2 top-2 h-7 gap-1 text-xs"
                      onClick={() => copyText(cliSnippet, 'MCP JSON config')}
                    >
                      <Copy className="h-3 w-3" /> Copy
                    </Button>
                  </div>
                </div>
              )}

              {activeTab === 'claude-chatgpt' && (
                <ol className="list-decimal list-inside space-y-2 text-sm text-muted-foreground">
                  <li>In <strong className="text-foreground">Claude</strong> (Settings -&gt; Connectors -&gt; Add custom connector) or <strong className="text-foreground">ChatGPT</strong> (Apps / Connectors -&gt; Custom MCP), paste <code className="rounded bg-muted px-1.5 py-0.5 font-mono text-xs text-amber-300 break-all">{endpoint}</code>.</li>
                  <li>Approve the PicklyPro OAuth 2.1 login prompt to link your active VIP account.</li>
                  <li>If your VIP subscription ends or you click Revoke All Tokens above, access stops immediately.</li>
                </ol>
              )}
            </Card>
          </div>
        ) : (
          <Card className="p-5 sm:p-6 border-amber-400/30 bg-card/85 space-y-3">
            <div className="flex flex-wrap items-center gap-2 text-sm font-bold text-amber-300">
              <Lock className="h-4 w-4 shrink-0" />
              <span>VIP Monthly Required to Connect</span>
              <code className="rounded bg-muted px-1.5 py-0.5 font-mono text-xs text-emerald-400">/mcp/vip</code>
            </div>
            <p className="text-xs sm:text-sm text-muted-foreground leading-relaxed">
              Your own Gemini, Claude, or ChatGPT subscription handles all reasoning and live web search across injury sites,
              lineup feeds, and team news, while PicklyPro streams verified Grade A picks directly into the conversation.
              Tokens expire automatically if your VIP subscription is not active.
            </p>
          </Card>
        )}

        {/* 6 VIP Data Feeds Overview */}
        <div className="space-y-3">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <h2 className="text-lg font-bold">What Your AI Assistant Can Analyze</h2>
            <span className="text-xs text-muted-foreground">6 live PicklyPro data feeds connected to Gemini, Claude &amp; ChatGPT</span>
          </div>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {VIP_TOOLS.map((t) => (
              <Card key={t.title} className="p-4 space-y-2.5 border-border/80 bg-card/85 min-w-0">
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-start gap-2.5 min-w-0">
                    <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-emerald-500/15 text-emerald-400">
                      <Check className="h-3 w-3 stroke-[3]" />
                    </span>
                    <h3 className="text-sm font-bold text-foreground leading-snug">{t.title}</h3>
                  </div>
                  <Badge variant="outline" className="shrink-0 border-amber-400/35 bg-amber-400/10 text-amber-300 text-[10px] font-semibold">
                    {t.tag}
                  </Badge>
                </div>
                <p className="text-xs text-muted-foreground leading-relaxed">{t.desc}</p>
              </Card>
            ))}
          </div>
        </div>

        <AuthDialog open={authOpen} onOpenChange={setAuthOpen} />
      </div>
    </div>
  )
}
