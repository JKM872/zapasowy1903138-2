// ============================================================================
// Pricing Page – High-conversion Pro spotlight with live verified Grade A stats,
// 3-card Pro showcase (Weekly / 3-Month Season Pass Hero / Monthly), visual
// feature previews, comparison matrix & interactive FAQ.
// ============================================================================
'use client'

import { Suspense, useEffect, useState } from 'react'
import Link from 'next/link'
import { trackFunnelEvent } from '@/lib/analytics'
import { useSearchParams, useRouter } from 'next/navigation'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import {
  ArrowRight,
  Bot,
  Brain,
  Check,
  ChevronDown,
  Copy,
  Crown,
  Flame,
  Globe,
  Layers,
  Loader2,
  Lock,
  ShieldCheck,
  Snowflake,
  Sparkles,
  Star,
  Tag,
  TrendingDown,
  Zap,
} from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { cn } from '@/lib/utils'
import { AuthDialog } from '@/components/auth/AuthDialog'
import { useAuthStore } from '@/store/authStore'
import { useSubscription } from '@/hooks/useSubscription'
import { ProWelcomeModal } from '@/components/pricing/ProWelcomeModal'
import { FESTIVE_HOLIDAY_ENABLED, HOLIDAY_PROMO, isHolidayPromoActive } from '@/lib/festive'
import * as api from '@/lib/api'

type DisplayCurrency = 'USD' | 'EUR' | 'GBP' | 'PLN' | 'JPY' | 'SGD' | 'HKD'

const CURRENCIES: Record<
  DisplayCurrency,
  { symbol: string; rate: number; decimals: number; region: string }
> = {
  USD: { symbol: '$', rate: 1, decimals: 2, region: 'US / Global' },
  EUR: { symbol: '€', rate: 0.92, decimals: 2, region: 'Europe' },
  GBP: { symbol: '£', rate: 0.79, decimals: 2, region: 'UK' },
  PLN: { symbol: 'zł ', rate: 3.95, decimals: 2, region: 'Poland' },
  JPY: { symbol: '¥', rate: 152, decimals: 0, region: 'Japan' },
  SGD: { symbol: 'S$', rate: 1.34, decimals: 2, region: 'Singapore' },
  HKD: { symbol: 'HK$', rate: 7.78, decimals: 0, region: 'Hong Kong' },
}

const CURRENCY_KEYS: DisplayCurrency[] = ['USD', 'EUR', 'GBP', 'PLN', 'JPY', 'SGD', 'HKD']

function formatLocalApprox(usd: number, curr: DisplayCurrency): string | null {
  if (curr === 'USD') return null
  const cfg = CURRENCIES[curr]
  const raw = usd * cfg.rate
  const formatted =
    cfg.decimals === 0
      ? Math.round(raw).toLocaleString('en-US')
      : raw.toFixed(cfg.decimals)
  return `≈ ${cfg.symbol}${formatted}`
}

const WEEKLY_FEATURES = [
  'All Grade A picks before kick-off (TOP + Totals)',
  'Full 10-match & H2H line-coverage tables',
  'Live 3h Smart Money Dropping Odds (≥10%)',
  'Full AI Decision Manager reasoning & trap risk',
  'Quarter-Kelly stake sizing & floor odds',
  'Flexible weekend trial, cancel in 1 click',
]

const QUARTERLY_FEATURES = [
  'Everything in Pro Weekly & Monthly for 90 days',
  'Only $15.00/mo ($3.46/wk, 50% off weekly)',
  'Save $45+ every quarter vs weekly billing',
  'Full Europe, Asia & Americas coverage (UCL, EPL, J1/K-League, NBA, NHL, Slams)',
  'Priority access to new markets & Pro alerts',
  'Zero 12-month lock-in, cancel anytime in 1 click',
]

const MONTHLY_FEATURES = [
  'Everything in Pro Weekly, billed once a month',
  'Pay 34% less than weekly ($4.61/wk vs $6.99/wk)',
  'Save over $10 every month vs weekly billing',
  'Full coverage across all 9 tracked sports (Europe, Asia & Americas)',
  'Switch plans or cancel anytime in Billing Portal',
]

const VIP_FEATURES = [
  'Everything in PicklyPro Pass (all Grade A picks, Totals & Smart Money)',
  'Exclusive Remote MCP server (https://picklypro.com/mcp/vip)',
  'Connect directly to Gemini, Claude & ChatGPT via OAuth 2.1 or API key',
  'Chat with your own AI to scan live web news, injuries & lineups on Grade A picks',
  '8 live VIP MCP tools (Grade A slate, Deep Dive, Totals, Smart Money, Coupons, Lineups, ROI guide)',
  'Instant key rotation, kill switch & 1-click AI Deep-Check prompts',
]

const COMPARISON_ROWS: { feature: string; free: string; pro: string; vip: string; proHighlight?: boolean; vipHighlight?: boolean }[] = [
  { feature: 'Daily schedule, odds & 9 sports coverage (EU, Asia & US)', free: 'Included', pro: 'Included', vip: 'Included' },
  { feature: 'Top Picks (Grade A before kick-off)', free: 'Settled history only', pro: 'Live + stake % & floor odds', vip: 'Live + MCP tool access', proHighlight: true },
  { feature: 'Lines & Totals (O/U, BTTS, Sets O/U)', free: 'Grade B/C + 3-row preview', pro: 'Grade A + 10-match tables', vip: 'Grade A + MCP tool access', proHighlight: true },
  { feature: 'Dropping Odds & Smart Money (≥10% drops)', free: 'Standard drops & history', pro: 'Live 3h Smart Money alerts', vip: 'Live 3h + MCP overlap feed', proHighlight: true },
  { feature: 'AI Decision Manager (Deep Analysis)', free: 'Headline verdict preview', pro: 'Full reasoning & trap risk', vip: 'Full reasoning + MCP Deep Dive', proHighlight: true },
  { feature: 'Authenticated Remote MCP (Gemini, Claude & ChatGPT)', free: 'Not included', pro: 'Not included', vip: 'Included (/mcp/vip + OAuth 2.1)', vipHighlight: true },
  { feature: '1-Click AI Deep-Check Prompt & Personal API Key', free: 'Not included', pro: 'Not included', vip: 'Included + instant key revocation', vipHighlight: true },
  { feature: 'Saved Matches (Watchlist) & My Picks', free: 'Included + auto-settlement', pro: 'Unlimited + coupon ROI', vip: 'Unlimited + coupon ROI' },
]

const FAQ_ITEMS = [
  {
    q: 'How does the VIP AI MCP connection for Gemini, Claude & ChatGPT work?',
    a: 'VIP Monthly unlocks our private authenticated MCP server at https://picklypro.com/mcp/vip. You connect it directly inside your own Gemini, Claude, or ChatGPT account (via OAuth 2.1 or a personal Bearer key). Your own AI pulls today unlocked Grade A picks from PicklyPro and scans live internet news, lineups, and injuries to help you decide which matches to play. Access expires automatically if your VIP subscription ends.',
  },
  {
    q: 'Can I cancel right after trying it for a week or month?',
    a: 'Yes. Every subscription includes 1-click self-service cancellation inside the Billing Portal right from this page. No emails, no retention hoops, and you keep full Pro access until the end of your paid period.',
  },
  {
    q: 'How do I know the Grade A record is real before paying?',
    a: 'Every single Grade A pick is timestamped before kick-off and stays permanently on our public Top Picks page with its opening odds, sharp closing line (CLV), and official settlement, including wins, losses, and withdrawals.',
  },
  {
    q: 'What unlocks immediately after payment?',
    a: 'Within seconds of completing checkout, your account unlocks all live Grade A picks on Top Picks and Lines & Totals, full 10-match + H2H line-coverage tables, live Smart Money Dropping Odds alerts, and full AI Decision Manager reasoning.',
  },
  {
    q: 'Why a 3-Month Season Pass instead of a 12-month lock-in?',
    a: 'Sports seasons run in sharp 90-day bursts (Champions League knockouts, NBA/NHL playoffs, Grand Slam swings). A 3-month pass gives you 50% off weekly pricing ($0.50/day) without locking you into a full year.',
  },
  {
    q: 'Is PicklyPro available in Europe and Asia?',
    a: 'Yes. PicklyPro covers 9 sports across Europe, Asia, the UK, and the Americas, automatically converts all kickoff times into your local browser timezone, supports all 5 global odds formats (DEC, HK, MY, UK, US), and checkout accepts cards, Apple Pay, Google Pay, Link, Revolut Pay, Klarna, BLIK and local payment methods across 135+ currencies.',
  },
]

export default function PricingPage() {
  return <PricingContent />
}

function PricingSearchSync({
  onSuccess,
  userId,
  refetch,
}: {
  onSuccess: () => void
  userId?: string
  refetch: () => void
}) {
  const searchParams = useSearchParams()
  const router = useRouter()
  const queryClient = useQueryClient()

  useEffect(() => {
    if (searchParams.get('success')) {
      onSuccess()
      let cancelled = false
      const syncNow = async () => {
        try {
          const fresh = await api.getSubscriptionStatus(true)
          if (!cancelled) {
            queryClient.setQueryData(['subscription', userId ?? 'anon'], fresh)
          }
        } catch {
          // ProWelcomeModal stays visible while status refreshes
        }
        if (!cancelled) {
          queryClient.invalidateQueries({ queryKey: ['subscription'] })
          queryClient.invalidateQueries({ queryKey: ['matches'] })
          queryClient.invalidateQueries({ queryKey: ['top-picks'] })
          queryClient.invalidateQueries({ queryKey: ['top-picks-pricing-proof'] })
          queryClient.invalidateQueries({ queryKey: ['totals-btts'] })
          queryClient.invalidateQueries({ queryKey: ['articles'] })
          queryClient.invalidateQueries({ queryKey: ['dropping-odds'] })
          queryClient.invalidateQueries({ queryKey: ['fan-favourites'] })
          queryClient.invalidateQueries({ queryKey: ['weekend-slip'] })
          refetch()
        }
      }
      const t = setTimeout(syncNow, 900)
      router.replace('/pricing')
      return () => {
        cancelled = true
        clearTimeout(t)
      }
    }
    if (searchParams.get('canceled')) {
      toast('Payment cancelled. You have not been charged.')
      router.replace('/pricing')
    }
  }, [searchParams, queryClient, refetch, router, userId, onSuccess])

  return null
}

function PricingContent() {
  const user = useAuthStore((s) => s.user)
  const { isSubscriber, isVip, isOwner, currentPeriodEnd, refetch } = useSubscription()
  const [authOpen, setAuthOpen] = useState(false)
  const [welcomeOpen, setWelcomeOpen] = useState(false)
  const [loadingPlan, setLoadingPlan] = useState<'weekly' | 'monthly' | 'quarterly' | 'vip' | 'portal' | null>(null)
  const [openFaq, setOpenFaq] = useState<number | null>(0)
  const [currency, setCurrency] = useState<DisplayCurrency>('USD')
  const holidayPromoAvailable = FESTIVE_HOLIDAY_ENABLED && isHolidayPromoActive()
  const [applyHolidayPromo, setApplyHolidayPromo] = useState<boolean>(holidayPromoAvailable)

  // Live verified stats from /api/top to anchor trust with real numbers
  const { data: topData } = useQuery({
    queryKey: ['top-picks-pricing-proof'],
    queryFn: api.getTopPicks,
    staleTime: 300_000,
    retry: 1,
  })

  const gradeA = topData?.byGrade?.A?.summary ?? topData?.byPlan?.pro?.summary
  const allTop = topData?.summary
  const gradeARoi = gradeA?.roi != null ? `${gradeA.roi > 0 ? '+' : ''}${gradeA.roi.toFixed(1)}%` : '+10.3%'
  const gradeAHit = gradeA?.hitRate != null ? `${gradeA.hitRate.toFixed(1)}%` : '62%+'
  const settledTotal = allTop?.settled ? `${allTop.settled.toLocaleString('en-GB')}+` : '700+'

  useEffect(() => {
    trackFunnelEvent('pricing_view', {}, 'pricing')
  }, [])

  const handleSubscribe = async (plan: 'weekly' | 'monthly' | 'quarterly' | 'vip') => {
    const activePromo = holidayPromoAvailable && applyHolidayPromo ? HOLIDAY_PROMO.code : undefined
    trackFunnelEvent('checkout_click', { plan, signedIn: Boolean(user), promo: activePromo ?? '' }, 'pricing')
    if (!user) {
      setAuthOpen(true)
      return
    }
    setLoadingPlan(plan)
    try {
      const { url } = await api.createCheckoutSession(user.email ?? undefined, plan, activePromo)
      if (url) {
        window.location.href = url
      } else {
        toast.error('Couldn’t start checkout. Please try again.')
      }
    } catch (err) {
      const raw = err instanceof Error ? err.message : ''
      if (raw.includes('503') || raw.toLowerCase().includes('not configured')) {
        toast.error('Checkout is being finalized on the server. Please try again shortly.')
      } else if (raw.includes('401')) {
        toast.error('Your session expired. Please sign in again.')
        setAuthOpen(true)
      } else {
        toast.error(raw || 'Couldn’t start checkout')
      }
    } finally {
      setLoadingPlan(null)
    }
  }

  const handleManage = async () => {
    trackFunnelEvent('billing_portal_click', {}, 'pricing')
    setLoadingPlan('portal')
    try {
      const { url } = await api.openBillingPortal()
      if (url) window.location.href = url
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Couldn’t open the billing portal')
    } finally {
      setLoadingPlan(null)
    }
  }

  return (
    <div className="relative overflow-hidden">
      {/* Subtle atmospheric emerald spotlight behind hero */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-x-0 top-0 h-[440px] bg-[radial-gradient(ellipse_70%_55%_at_50%_-10%,rgba(16,185,129,0.22),transparent_70%)]"
      />

      <div className="relative mx-auto max-w-6xl px-4 py-8 sm:py-12 space-y-12">
        {/* ── 1. High-Impact Hero + Live Verified Proof Strip ── */}
        <div className="text-center space-y-5">
          <div className="inline-flex items-center gap-2 rounded-full border border-emerald-500/35 bg-emerald-500/10 px-3.5 py-1 text-xs font-medium text-emerald-500 shadow-xs">
            <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-500" />
            <span>PicklyPro · Live Publicly Audited Model</span>
          </div>

          <h1 className="mx-auto max-w-3xl text-3xl sm:text-5xl font-extrabold tracking-tight leading-[1.08]">
            Stop guessing.{' '}
            <span className="bg-gradient-to-r from-emerald-400 via-teal-300 to-emerald-500 bg-clip-text text-transparent">
              Unlock our Grade A edge.
            </span>
          </h1>

          <p className="mx-auto max-w-2xl text-sm sm:text-base text-muted-foreground leading-relaxed">
            Every settled pick stays public forever so you can check the numbers yourself.
            Upgrade for less than <strong className="text-foreground">$0.50/day</strong> to unlock
            live Grade A selections, full 10-match O/U &amp; H2H tables, and 3-hour Smart Money alerts.
          </p>

          {/* Live Verified Proof Metrics Bar */}
          <div className="mx-auto max-w-3xl grid grid-cols-2 sm:grid-cols-4 gap-2.5 pt-2">
            <div className="rounded-xl border border-emerald-500/25 bg-card/80 backdrop-blur px-3 py-3">
              <p className="text-[10px] uppercase tracking-wider text-muted-foreground">Grade A ROI</p>
              <p className="mt-0.5 text-xl sm:text-2xl font-extrabold font-mono tabular-nums text-emerald-400">
                {gradeARoi}
              </p>
              <p className="text-[10px] text-muted-foreground">verified flat record</p>
            </div>
            <div className="rounded-xl border border-border/80 bg-card/80 backdrop-blur px-3 py-3">
              <p className="text-[10px] uppercase tracking-wider text-muted-foreground">Grade A Hit Rate</p>
              <p className="mt-0.5 text-xl sm:text-2xl font-extrabold font-mono tabular-nums text-foreground">
                {gradeAHit}
              </p>
              <p className="text-[10px] text-muted-foreground">top-tier selectivity</p>
            </div>
            <div className="rounded-xl border border-border/80 bg-card/80 backdrop-blur px-3 py-3">
              <p className="text-[10px] uppercase tracking-wider text-muted-foreground">Audited Picks</p>
              <p className="mt-0.5 text-xl sm:text-2xl font-extrabold font-mono tabular-nums text-foreground">
                {settledTotal}
              </p>
              <Link href="/top" className="text-[10px] text-emerald-500 hover:underline">
                Inspect record →
              </Link>
            </div>
            <div className="rounded-xl border border-border/80 bg-card/80 backdrop-blur px-3 py-3">
              <p className="text-[10px] uppercase tracking-wider text-muted-foreground">Daily Cost</p>
              <p className="mt-0.5 text-xl sm:text-2xl font-extrabold font-mono tabular-nums text-emerald-400">
                $0.50
              </p>
              <p className="text-[10px] text-muted-foreground">on 3-Month Pass</p>
            </div>
          </div>
        </div>

        {isSubscriber && (
          <div className="rounded-2xl border border-emerald-500/45 bg-gradient-to-r from-emerald-500/15 via-card to-amber-500/10 p-5 shadow-lg shadow-emerald-500/10">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div className="space-y-1">
                <div className="flex items-center gap-2">
                  <Crown className="h-5 w-5 text-amber-400" />
                  <span className="text-base font-extrabold tracking-tight text-foreground">
                    {isOwner
                      ? 'Owner VIP AI Access Active'
                      : isVip
                        ? 'PicklyPro VIP AI Monthly is Active'
                        : 'PicklyPro Pass is Active on Your Account'}
                  </span>
                </div>
                <p className="text-xs text-muted-foreground">
                  {isVip || isOwner
                    ? 'All Grade A picks, Smart Money alerts, and authenticated AI MCP access (/mcp/vip) are unlocked'
                    : 'All Grade A picks, Smart Money alerts, and full 10-match tables are unlocked'}
                  {currentPeriodEnd ? ` · renews ${new Date(currentPeriodEnd).toLocaleDateString('en-GB')}` : ''}.
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                {(isVip || isOwner) ? (
                  <Button asChild size="sm" className="h-8 gap-1.5 bg-amber-400 text-xs font-bold text-slate-950 hover:bg-amber-300">
                    <Link href="/vip-mcp"><Bot className="h-3.5 w-3.5" /> AI MCP Setup</Link>
                  </Button>
                ) : (
                  <Button
                    type="button"
                    size="sm"
                    onClick={() => handleSubscribe('vip')}
                    disabled={loadingPlan !== null}
                    className="h-8 gap-1.5 bg-amber-400 text-xs font-bold text-slate-950 hover:bg-amber-300"
                  >
                    <Bot className="h-3.5 w-3.5" /> Upgrade to VIP AI
                  </Button>
                )}
                <Button asChild size="sm" className="h-8 text-xs font-semibold">
                  <Link href="/top">Grade A Picks</Link>
                </Button>
                <Button asChild size="sm" variant="outline" className="h-8 text-xs">
                  <Link href="/dropping-odds">Smart Money</Link>
                </Button>
                <Button asChild size="sm" variant="outline" className="h-8 text-xs">
                  <Link href="/totals">Lines &amp; Totals</Link>
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="ghost"
                  className="h-8 text-xs"
                  onClick={handleManage}
                  disabled={loadingPlan !== null}
                >
                  Manage Plan
                </Button>
              </div>
            </div>
          </div>
        )}

        {/* Global currency reference selector (visual estimator only — checkout handles local conversion) */}
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border/70 bg-card/60 px-4 py-2.5 text-xs">
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center gap-1.5 font-medium text-muted-foreground">
              <Globe className="h-3.5 w-3.5 text-emerald-500" />
              View approx. local price:
            </span>
            <div className="flex flex-wrap gap-1" role="group" aria-label="Reference display currency">
              {CURRENCY_KEYS.map((c) => (
                <button
                  key={c}
                  type="button"
                  onClick={() => setCurrency(c)}
                  aria-pressed={currency === c}
                  title={CURRENCIES[c].region}
                  className={cn(
                    'rounded-md border px-2 py-0.5 font-mono text-[11px] font-semibold transition-colors',
                    currency === c
                      ? 'border-emerald-500 bg-emerald-500/15 text-emerald-400'
                      : 'border-border/60 bg-background/50 text-muted-foreground hover:text-foreground',
                  )}
                >
                  {c}
                </button>
              ))}
            </div>
          </div>
          <span className="text-[11px] text-muted-foreground">
            Europe, Asia, UK &amp; Americas · 135+ currencies accepted via Card, Apple Pay, Google Pay &amp; Link
          </span>
        </div>

        {/* Holiday -50% Promo Code Strip */}
        {holidayPromoAvailable && !(isVip || isOwner) && (
          <div className="flex flex-col gap-3 rounded-xl border border-amber-400/40 bg-gradient-to-r from-emerald-950/70 via-card to-amber-950/40 p-4 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex items-start gap-2.5">
              <Snowflake className="mt-0.5 h-5 w-5 shrink-0 text-amber-300" />
              <div className="space-y-0.5">
                <p className="text-sm font-bold text-foreground">
                  Holiday Promo: 50% OFF your first billing period with code{' '}
                  <span className="rounded bg-amber-400/20 px-1.5 py-0.5 font-mono text-amber-300">
                    {HOLIDAY_PROMO.code}
                  </span>
                </p>
                <p className="text-xs text-muted-foreground">
                  Valid on Weekly, Monthly, 3-Month Season Pass, and VIP AI Monthly until {HOLIDAY_PROMO.validUntilLabel}. Discount applies automatically at Stripe Checkout.
                </p>
              </div>
            </div>
            <div className="flex flex-wrap items-center gap-2 shrink-0">
              <Button
                type="button"
                variant="outline"
                size="sm"
                className="h-8 gap-1.5 border-amber-400/40 text-xs font-mono"
                onClick={() => {
                  try {
                    void navigator.clipboard.writeText(HOLIDAY_PROMO.code)
                    toast.success(`Copied promo code ${HOLIDAY_PROMO.code}`)
                  } catch {
                    toast.info(`Code: ${HOLIDAY_PROMO.code}`)
                  }
                }}
              >
                <Copy className="h-3.5 w-3.5" />
                Copy {HOLIDAY_PROMO.code}
              </Button>
              <Button
                type="button"
                size="sm"
                onClick={() => setApplyHolidayPromo((v) => !v)}
                className={cn(
                  'h-8 gap-1.5 text-xs font-semibold',
                  applyHolidayPromo
                    ? 'bg-amber-400 text-slate-950 hover:bg-amber-300'
                    : 'bg-muted text-foreground hover:bg-muted/80',
                )}
              >
                <Tag className="h-3.5 w-3.5" />
                {applyHolidayPromo ? 'HOLIDAY50 Applied (-50%)' : 'Apply HOLIDAY50 (-50%)'}
              </Button>
            </div>
          </div>
        )}

        {/* Row 1: 3-Column PicklyPro Pass Spotlight (clean, spacious alignment) */}
        <div className="grid gap-6 lg:grid-cols-3 lg:items-stretch pt-2">
          {/* LEFT: Pro Weekly ($6.99/wk) */}
          <Card className="relative flex flex-col justify-between rounded-2xl border-border/80 bg-card/85 p-6 backdrop-blur transition-all hover:border-border">
            <div>
              <div className="flex items-center justify-between gap-2 mb-4">
                <Badge variant="secondary" className="gap-1 text-[11px] whitespace-nowrap">
                  <Zap className="h-3 w-3 text-amber-400" /> Weekend Pass
                </Badge>
                <span className="text-[11px] text-muted-foreground whitespace-nowrap">Flexible</span>
              </div>

              <h2 className="text-xl font-bold">Pro Weekly</h2>
              <p className="mt-1 text-xs text-muted-foreground">
                Test PicklyPro Pass over a live weekend slate before committing longer.
              </p>

              <div className="my-6 pb-5 border-b border-border/60">
                <div className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
                  <span className="text-4xl font-extrabold tracking-tight tabular-nums whitespace-nowrap">
                    {holidayPromoAvailable && applyHolidayPromo ? '$3.50' : '$6.99'}
                  </span>
                  <span className="text-sm text-muted-foreground whitespace-nowrap">
                    {holidayPromoAvailable && applyHolidayPromo ? 'first week' : '/week'}
                  </span>
                  {holidayPromoAvailable && applyHolidayPromo && (
                    <span className="text-sm line-through text-muted-foreground/65 tabular-nums whitespace-nowrap">$6.99</span>
                  )}
                </div>
                {formatLocalApprox(holidayPromoAvailable && applyHolidayPromo ? 3.5 : 6.99, currency) && (
                  <p className="mt-1 text-xs font-mono font-medium text-emerald-400">
                    {formatLocalApprox(holidayPromoAvailable && applyHolidayPromo ? 3.5 : 6.99, currency)}/wk · billed in USD
                  </p>
                )}
                <p className="mt-1.5 text-xs text-muted-foreground">
                  {holidayPromoAvailable && applyHolidayPromo
                    ? '50% off first week with HOLIDAY50, then $6.99/wk · cancel in 1 click'
                    : 'Equals ~$30.29/mo billed weekly · cancel in 1 click'}
                </p>
              </div>

              <ul className="space-y-2.5">
                {WEEKLY_FEATURES.map((f) => (
                  <li key={f} className="flex items-start gap-2.5 text-sm">
                    <span className="mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-emerald-500/15 text-emerald-500">
                      <Check className="h-2.5 w-2.5 stroke-[3]" />
                    </span>
                    <span className="text-foreground/90">{f}</span>
                  </li>
                ))}
              </ul>
            </div>

            <div className="mt-7 pt-2">
              {isSubscriber ? (
                <div className="space-y-2">
                  <Button variant="outline" className="h-10 w-full gap-1.5" disabled>
                    <Crown className="h-4 w-4 text-amber-400" /> Pro Active
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    className="w-full text-xs text-muted-foreground"
                    onClick={handleManage}
                    disabled={loadingPlan !== null}
                  >
                    {loadingPlan === 'portal' && <Loader2 className="mr-1.5 h-3.5 w-3.5 animate-spin" />}
                    Manage or cancel subscription
                  </Button>
                </div>
              ) : (
                <Button
                  variant="outline"
                  className="h-11 w-full gap-2 font-semibold hover:border-emerald-500/50 hover:bg-emerald-500/5"
                  onClick={() => handleSubscribe('weekly')}
                  disabled={loadingPlan !== null}
                >
                  {loadingPlan === 'weekly' ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <Lock className="h-4 w-4 shrink-0" />
                  )}
                  <span>
                    {user
                      ? holidayPromoAvailable && applyHolidayPromo ? 'Start Weekly ($3.50)' : 'Start Weekly ($6.99)'
                      : holidayPromoAvailable && applyHolidayPromo ? 'Weekly Pass ($3.50)' : 'Weekly Pass ($6.99)'}
                  </span>
                </Button>
              )}
            </div>
          </Card>

          {/* CENTER HERO: 3-Month Season Pass ($44.99 - SAVE 50%) */}
          <Card
            className={cn(
              'relative flex flex-col justify-between rounded-2xl p-6 transition-all',
              'border-2 border-emerald-500/80 bg-gradient-to-b from-emerald-500/[0.12] via-card to-card',
              'shadow-[0_0_55px_-14px_rgba(16,185,129,0.40)]',
            )}
          >
            <div className="absolute inset-x-6 top-0 h-[2px] bg-gradient-to-r from-transparent via-emerald-400 to-transparent" />
            <div className="absolute -top-3.5 left-1/2 -translate-x-1/2 whitespace-nowrap">
              <Badge className="gap-1.5 rounded-full bg-gradient-to-r from-emerald-500 to-teal-400 px-3.5 py-1 text-[11px] font-bold text-slate-950 shadow-md">
                <Crown className="h-3.5 w-3.5" /> MOST POPULAR · SAVE 50%
              </Badge>
            </div>

            <div className="pt-2">
              <div className="flex items-center justify-between gap-2 mb-3">
                <span className="text-xs font-semibold uppercase tracking-wider text-emerald-400 whitespace-nowrap">
                  3-Month Pass
                </span>
                <span className="rounded-full bg-emerald-500/15 px-2.5 py-0.5 text-[11px] font-bold text-emerald-400 whitespace-nowrap">
                  50% Off
                </span>
              </div>

              <h2 className="text-2xl font-extrabold tracking-tight">Pro Quarterly</h2>
              <p className="mt-1 text-xs text-muted-foreground">
                Best value for serious bettors: full 90-day edge with zero 1-year lock-in.
              </p>

              <div className="my-6 pb-5 border-b border-emerald-500/20">
                <div className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
                  <span className="text-4xl font-extrabold tracking-tight tabular-nums text-foreground whitespace-nowrap">
                    {holidayPromoAvailable && applyHolidayPromo ? '$7.50' : '$15'}
                  </span>
                  <span className="text-sm font-medium text-muted-foreground whitespace-nowrap">/month</span>
                  <span className="text-sm line-through text-muted-foreground/60 tabular-nums whitespace-nowrap">
                    {holidayPromoAvailable && applyHolidayPromo ? '$15.00' : '$30.29'}
                  </span>
                </div>
                <p className="mt-2 text-xs font-semibold text-emerald-400">
                  {holidayPromoAvailable && applyHolidayPromo
                    ? 'First 3 months $22.50 with HOLIDAY50 (then $44.99 / 3 mo)'
                    : 'Billed $44.99 every 3 months ($3.46/wk · save $45+ vs weekly)'}
                </p>
                {formatLocalApprox(holidayPromoAvailable && applyHolidayPromo ? 22.5 : 44.99, currency) && (
                  <p className="mt-1 text-xs font-mono font-medium text-foreground/85">
                    {formatLocalApprox(holidayPromoAvailable && applyHolidayPromo ? 22.5 : 44.99, currency)} / 3 months · billed in USD
                  </p>
                )}
              </div>

              <ul className="space-y-2.5">
                {QUARTERLY_FEATURES.map((f) => (
                  <li key={f} className="flex items-start gap-2.5 text-sm">
                    <span className="mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-emerald-500 text-slate-950">
                      <Check className="h-2.5 w-2.5 stroke-[3]" />
                    </span>
                    <span className="font-medium text-foreground">{f}</span>
                  </li>
                ))}
              </ul>
            </div>

            <div className="mt-7 pt-2 space-y-2.5">
              {isSubscriber ? (
                <div className="space-y-2">
                  <Button className="h-11 w-full gap-2 text-sm font-bold" disabled>
                    <Crown className="h-4 w-4" /> PicklyPro Pass Active
                  </Button>
                  {currentPeriodEnd && (
                    <p className="text-center text-xs text-muted-foreground">
                      Renews {new Date(currentPeriodEnd).toLocaleDateString('en-GB')}
                    </p>
                  )}
                </div>
              ) : (
                <>
                  <Button
                    className="group h-11 w-full gap-2 rounded-xl bg-gradient-to-r from-emerald-500 via-emerald-500 to-teal-400 text-sm font-bold text-slate-950 shadow-lg shadow-emerald-500/30 transition-all hover:scale-[1.01] hover:shadow-emerald-500/45"
                    onClick={() => handleSubscribe('quarterly')}
                    disabled={loadingPlan !== null}
                  >
                    {loadingPlan === 'quarterly' ? (
                      <Loader2 className="h-4 w-4 animate-spin" />
                    ) : (
                      <Crown className="h-4 w-4 shrink-0" />
                    )}
                    <span>
                      {holidayPromoAvailable && applyHolidayPromo
                        ? 'Get 3-Month Pass ($22.50)'
                        : 'Get 3-Month Pass ($44.99)'}
                    </span>
                    <ArrowRight className="h-4 w-4 shrink-0 transition-transform group-hover:translate-x-0.5" />
                  </Button>
                  <p className="text-center text-[11px] text-muted-foreground">
                    Instant unlock · Cancel anytime in 1 click ·{' '}
                    <Link href="/terms" className="underline hover:text-foreground">Terms</Link> &amp;{' '}
                    <Link href="/privacy" className="underline hover:text-foreground">Privacy</Link>
                  </p>
                </>
              )}
            </div>
          </Card>

          {/* RIGHT: Pro Monthly ($19.99/mo - Save 34%) */}
          <Card className="relative flex flex-col justify-between rounded-2xl border-emerald-500/30 bg-card/85 p-6 backdrop-blur transition-all hover:border-emerald-500/55">
            <div>
              <div className="flex items-center justify-between gap-2 mb-4">
                <Badge variant="outline" className="gap-1 border-emerald-500/40 bg-emerald-500/10 text-[11px] text-emerald-400 whitespace-nowrap">
                  <Flame className="h-3 w-3" /> Save 34%
                </Badge>
                <span className="text-[11px] text-muted-foreground whitespace-nowrap">Monthly billing</span>
              </div>

              <h2 className="text-xl font-bold">Pro Monthly</h2>
              <p className="mt-1 text-xs text-muted-foreground">
                Pay 34% less than weekly with simple month-to-month flexibility.
              </p>

              <div className="my-6 pb-5 border-b border-border/60">
                <div className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
                  <span className="text-4xl font-extrabold tracking-tight tabular-nums whitespace-nowrap">
                    {holidayPromoAvailable && applyHolidayPromo ? '$10.00' : '$19.99'}
                  </span>
                  <span className="text-sm text-muted-foreground whitespace-nowrap">
                    {holidayPromoAvailable && applyHolidayPromo ? 'first month' : '/month'}
                  </span>
                  <span className="text-sm line-through text-muted-foreground/65 tabular-nums whitespace-nowrap">
                    {holidayPromoAvailable && applyHolidayPromo ? '$19.99' : '$30.29'}
                  </span>
                </div>
                {formatLocalApprox(holidayPromoAvailable && applyHolidayPromo ? 10.0 : 19.99, currency) && (
                  <p className="mt-1 text-xs font-mono font-medium text-emerald-400">
                    {formatLocalApprox(holidayPromoAvailable && applyHolidayPromo ? 10.0 : 19.99, currency)}/mo · billed in USD
                  </p>
                )}
                <p className="mt-1.5 text-xs font-medium text-emerald-400">
                  {holidayPromoAvailable && applyHolidayPromo
                    ? '50% off first month with HOLIDAY50, then $19.99/mo'
                    : '$4.61/week vs $6.99/wk · save $10+/month'}
                </p>
              </div>

              <ul className="space-y-2.5">
                {MONTHLY_FEATURES.map((f) => (
                  <li key={f} className="flex items-start gap-2.5 text-sm">
                    <span className="mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-emerald-500/15 text-emerald-500">
                      <Check className="h-2.5 w-2.5 stroke-[3]" />
                    </span>
                    <span className="text-foreground/90">{f}</span>
                  </li>
                ))}
              </ul>
            </div>

            <div className="mt-7 pt-2">
              {isSubscriber ? (
                <Button variant="outline" className="h-10 w-full gap-1.5" disabled>
                  <Crown className="h-4 w-4 text-amber-400" /> Pro Active
                </Button>
              ) : (
                <Button
                  variant="outline"
                  className="h-11 w-full gap-2 border-emerald-500/50 bg-emerald-500/10 font-semibold text-emerald-400 hover:bg-emerald-500/20 hover:text-emerald-300"
                  onClick={() => handleSubscribe('monthly')}
                  disabled={loadingPlan !== null}
                >
                  {loadingPlan === 'monthly' ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <Sparkles className="h-4 w-4 shrink-0" />
                  )}
                  <span>
                    {holidayPromoAvailable && applyHolidayPromo
                      ? 'Start Monthly ($10.00)'
                      : 'Start Monthly ($19.99)'}
                  </span>
                </Button>
              )}
            </div>
          </Card>
        </div>

        {/* Row 2: Full-Width Flagship VIP AI Monthly Horizontal Spotlight (Championship Gold) */}
        <Card className="relative overflow-hidden rounded-2xl border-2 border-amber-400/55 bg-gradient-to-br from-amber-500/[0.11] via-card to-emerald-500/[0.06] shadow-[0_0_55px_-20px_rgba(245,158,11,0.35)]">
          <div className="absolute inset-x-10 top-0 h-[2px] bg-gradient-to-r from-transparent via-amber-400 to-transparent" />
          <div className="grid gap-6 p-6 sm:p-8 lg:grid-cols-12 lg:items-center">
            <div className="space-y-4 lg:col-span-7">
              <div className="flex flex-wrap items-center gap-2">
                <Badge className="gap-1.5 rounded-full border border-amber-400/40 bg-amber-400/20 px-3 py-1 text-[11px] font-bold text-amber-300">
                  <Crown className="h-3.5 w-3.5" /> VIP EXCLUSIVE · AI MCP
                </Badge>
                <Badge variant="outline" className="border-border/80 bg-background/60 text-[11px] font-medium text-foreground/85">
                  Gemini · Claude · ChatGPT
                </Badge>
              </div>

              <div>
                <h2 className="text-2xl sm:text-3xl font-extrabold tracking-tight text-foreground">
                  VIP AI Monthly
                </h2>
                <p className="mt-1.5 text-sm text-muted-foreground leading-relaxed">
                  Plug live unlocked PicklyPro Grade A picks directly into your own Gemini, Claude, or ChatGPT chat via authenticated MCP. Your AI scans live web news, lineups, and late injuries before you bet.
                </p>
              </div>

              <ul className="grid gap-x-5 gap-y-2.5 sm:grid-cols-2">
                {VIP_FEATURES.map((f) => (
                  <li key={f} className="flex items-start gap-2.5 text-xs sm:text-sm">
                    <span className="mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-amber-400/20 text-amber-400">
                      <Check className="h-2.5 w-2.5 stroke-[3]" />
                    </span>
                    <span className="text-foreground/95 leading-snug">{f}</span>
                  </li>
                ))}
              </ul>
            </div>

            <div className="lg:col-span-5">
              <div className="rounded-xl border border-amber-400/30 bg-background/75 p-5 sm:p-6 space-y-4">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold uppercase tracking-wider text-amber-300">
                    Monthly VIP Access
                  </span>
                  <span className="rounded-full bg-emerald-500/15 px-2 py-0.5 text-[11px] font-semibold text-emerald-400">
                    Auto-expiring MCP
                  </span>
                </div>

                <div>
                  <div className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
                    <span className="text-4xl font-extrabold tracking-tight tabular-nums text-foreground whitespace-nowrap">
                      {holidayPromoAvailable && applyHolidayPromo ? '$20.00' : '$39.99'}
                    </span>
                    <span className="text-sm text-muted-foreground whitespace-nowrap">
                      {holidayPromoAvailable && applyHolidayPromo ? 'first month' : '/month'}
                    </span>
                    {holidayPromoAvailable && applyHolidayPromo && (
                      <span className="text-sm line-through text-muted-foreground/65 tabular-nums whitespace-nowrap">$39.99</span>
                    )}
                  </div>
                  {formatLocalApprox(holidayPromoAvailable && applyHolidayPromo ? 20.0 : 39.99, currency) && (
                    <p className="mt-1 text-xs font-mono font-medium text-amber-300">
                      {formatLocalApprox(holidayPromoAvailable && applyHolidayPromo ? 20.0 : 39.99, currency)}/mo · billed in USD
                    </p>
                  )}
                  <p className="mt-1.5 text-xs text-muted-foreground">
                    {holidayPromoAvailable && applyHolidayPromo
                      ? '50% off first month with HOLIDAY50, then $39.99/mo · cancel in 1 click'
                      : 'Includes everything in Pro Pass + private /mcp/vip · cancel in 1 click'}
                  </p>
                </div>

                <div className="space-y-2.5 pt-1">
                  {(isVip || isOwner) ? (
                    <Button asChild className="h-11 w-full gap-2 rounded-xl bg-gradient-to-r from-amber-400 via-amber-300 to-yellow-400 text-sm font-bold text-slate-950 hover:brightness-105">
                      <Link href="/vip-mcp">
                        <Bot className="h-4 w-4" /> Open VIP MCP Setup
                      </Link>
                    </Button>
                  ) : (
                    <Button
                      className="group h-11 w-full gap-2 rounded-xl bg-gradient-to-r from-amber-400 via-amber-300 to-yellow-400 text-sm font-bold text-slate-950 shadow-lg shadow-amber-500/20 transition-all hover:brightness-105"
                      onClick={() => handleSubscribe('vip')}
                      disabled={loadingPlan !== null}
                    >
                      {loadingPlan === 'vip' ? (
                        <Loader2 className="h-4 w-4 animate-spin" />
                      ) : (
                        <Bot className="h-4 w-4 shrink-0" />
                      )}
                      <span>
                        {isSubscriber
                          ? holidayPromoAvailable && applyHolidayPromo ? 'Upgrade to VIP ($20.00)' : 'Upgrade to VIP ($39.99)'
                          : holidayPromoAvailable && applyHolidayPromo ? 'Unlock VIP AI ($20.00)' : 'Unlock VIP AI ($39.99)'}
                      </span>
                      <ArrowRight className="h-4 w-4 shrink-0 transition-transform group-hover:translate-x-0.5" />
                    </Button>
                  )}
                  <Link
                    href="/vip-mcp"
                    className="block text-center text-xs font-medium text-amber-300 hover:underline"
                  >
                    Explore all 8 VIP MCP tools &amp; Gemini setup →
                  </Link>
                </div>
              </div>
            </div>
          </div>
        </Card>

        {/* ── 3. Clean Horizontal Free Plan Bar (Zero Competition with Paid Cards) ── */}
        <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-border/80 bg-muted/25 px-5 py-4 text-sm">
          <div className="space-y-0.5">
            <p className="font-semibold text-foreground">
              Want to check the data first? <span className="text-emerald-400">Free plan is $0 forever.</span>
            </p>
            <p className="text-xs text-muted-foreground">
              Includes Grade B &amp; C picks across 9 sports, daily AI Newsroom previews, Saved Matches watchlist, and 100% of our settled Grade A archive.
            </p>
          </div>
          <Button asChild variant="outline" size="sm" className="shrink-0 gap-1.5">
            <Link href="/top">
              Audit settled Grade A record <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </Button>
        </div>

        {/* ── 4. Visual "What Unlocks Inside PicklyPro Pass" Showcase ── */}
        <div className="space-y-4">
          <div className="text-center space-y-1">
            <p className="text-xs font-semibold uppercase tracking-wider text-emerald-400">
              Instant Access After Checkout
            </p>
            <h2 className="text-2xl font-bold tracking-tight">Everything you unlock in PicklyPro Pass</h2>
          </div>

          <div className="grid gap-4 md:grid-cols-3">
            {/* Preview 1: Grade A Top Picks */}
            <div className="rounded-xl border border-border/80 bg-card/90 p-5 space-y-3">
              <div className="flex items-center justify-between">
                <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-emerald-500/15 text-emerald-400">
                  <Star className="h-4 w-4" />
                </span>
                <Badge className="bg-emerald-500/15 text-emerald-400 border-emerald-500/30 text-[10px]">
                  Grade A · {gradeARoi} ROI
                </Badge>
              </div>
              <div>
                <h3 className="font-bold text-base">Pre-Match Grade A Selections</h3>
                <p className="mt-1 text-xs text-muted-foreground leading-relaxed">
                  Our tightest statistical filter across 9 sports, complete with quarter-Kelly stake %,
                  best available bookmaker price, and exact &ldquo;Don&apos;t bet below&rdquo; floor odds.
                </p>
              </div>
              <div className="rounded-lg border border-emerald-500/20 bg-emerald-500/[0.05] px-3 py-2 font-mono text-[11px] flex items-center justify-between">
                <span className="text-emerald-400 font-semibold">GRADE A · 2.5% stake</span>
                <span className="text-muted-foreground">Floor ≥ 1.82</span>
              </div>
            </div>

            {/* Preview 2: Full 10-Match O/U & H2H Coverage */}
            <div className="rounded-xl border border-border/80 bg-card/90 p-5 space-y-3">
              <div className="flex items-center justify-between">
                <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-sky-500/15 text-sky-400">
                  <Layers className="h-4 w-4" />
                </span>
                  <Badge variant="outline" className="border-sky-500/30 bg-sky-500/10 text-sky-400 text-[10px]">
                  Sharp Market Lines
                </Badge>
              </div>
              <div>
                <h3 className="font-bold text-base">Full 10-Match &amp; H2H Hit Tables</h3>
                <p className="mt-1 text-xs text-muted-foreground leading-relaxed">
                  Inspect every Over/Under, BTTS, and Sets O/U line anchored to benchmark market prices,
                  with complete 10-game home, away, and head-to-head HIT/MISS breakdowns.
                </p>
              </div>
              <div className="rounded-lg border border-sky-500/20 bg-sky-500/[0.05] px-3 py-2 font-mono text-[11px] flex items-center justify-between">
                <span className="text-sky-400 font-semibold">COVERED 16/20 (80%)</span>
                <span className="text-emerald-400">Edge +11.4%</span>
              </div>
            </div>

            {/* Preview 3: Smart Money + AI Decision Manager */}
            <div className="rounded-xl border border-border/80 bg-card/90 p-5 space-y-3">
              <div className="flex items-center justify-between">
                <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-amber-500/15 text-amber-400">
                  <TrendingDown className="h-4 w-4" />
                </span>
                <Badge variant="outline" className="border-amber-500/30 bg-amber-500/10 text-amber-400 text-[10px]">
                  Live 3h Feed
                </Badge>
              </div>
              <div>
                <h3 className="font-bold text-base">Smart Money &amp; AI Decision Manager</h3>
                <p className="mt-1 text-xs text-muted-foreground leading-relaxed">
                  Catch sharp ≥10% market drops as money comes in, see when our model agrees with the move,
                  and read full AI Decision Manager trap-risk breakdowns.
                </p>
              </div>
              <div className="rounded-lg border border-amber-500/20 bg-amber-500/[0.05] px-3 py-2 font-mono text-[11px] flex items-center justify-between">
                <span className="text-amber-400 font-semibold flex items-center gap-1">
                  <Brain className="h-3 w-3" /> 2.35 → 1.88 (-20%)
                </span>
                <span className="text-emerald-400">Low trap risk</span>
              </div>
            </div>
          </div>
        </div>

        {/* Free vs Pro vs VIP Side-by-Side Matrix */}
        <div className="space-y-3">
          <h2 className="text-xl font-bold tracking-tight">Free vs PicklyPro Pass vs VIP AI Monthly</h2>
          <div className="overflow-x-auto rounded-xl border border-border/80 bg-card">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b bg-muted/40 text-left text-xs uppercase tracking-wide text-muted-foreground">
                  <th className="px-4 py-3.5 font-semibold">Feature</th>
                  <th className="px-4 py-3.5 font-semibold">Free ($0)</th>
                  <th className="px-4 py-3.5 font-semibold text-emerald-400">
                    PicklyPro Pass
                  </th>
                  <th className="px-4 py-3.5 font-semibold text-amber-400">
                    VIP AI Monthly ($39.99)
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border/60">
                {COMPARISON_ROWS.map((row) => (
                  <tr key={row.feature} className="hover:bg-muted/20 transition-colors">
                    <td className="px-4 py-3 font-medium">{row.feature}</td>
                    <td className="px-4 py-3 text-xs sm:text-sm text-muted-foreground">{row.free}</td>
                    <td className="px-4 py-3 font-medium text-foreground">
                      <span className="inline-flex items-center gap-2">
                        {row.pro !== 'Not included' && (
                          <span
                            className={cn(
                              'flex h-4 w-4 shrink-0 items-center justify-center rounded-full',
                              row.proHighlight
                                ? 'bg-emerald-500 text-slate-950'
                                : 'bg-emerald-500/15 text-emerald-500',
                            )}
                          >
                            <Check className="h-2.5 w-2.5 stroke-[3]" />
                          </span>
                        )}
                        <span className={cn('text-xs sm:text-sm', row.pro === 'Not included' && 'text-muted-foreground')}>
                          {row.pro}
                        </span>
                      </span>
                    </td>
                    <td className="px-4 py-3 font-medium text-foreground">
                      <span className="inline-flex items-center gap-2">
                        <span
                          className={cn(
                            'flex h-4 w-4 shrink-0 items-center justify-center rounded-full',
                            row.vipHighlight
                              ? 'bg-amber-400 text-slate-950'
                              : 'bg-amber-400/15 text-amber-400',
                          )}
                        >
                          <Check className="h-2.5 w-2.5 stroke-[3]" />
                        </span>
                        <span className={cn('text-xs sm:text-sm', row.vipHighlight && 'text-amber-300 font-semibold')}>
                          {row.vip}
                        </span>
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {/* ── 6. Compact Conversion FAQ ── */}
        <div className="space-y-3">
          <h2 className="text-xl font-bold tracking-tight">Common questions</h2>
          <div className="divide-y divide-border/70 rounded-xl border border-border/80 bg-card overflow-hidden">
            {FAQ_ITEMS.map((item, idx) => {
              const isOpen = openFaq === idx
              return (
                <div key={item.q}>
                  <button
                    type="button"
                    onClick={() => setOpenFaq(isOpen ? null : idx)}
                    className="flex w-full items-center justify-between gap-4 px-5 py-4 text-left text-sm font-semibold hover:bg-muted/30 transition-colors"
                  >
                    <span>{item.q}</span>
                    <ChevronDown
                      className={cn(
                        'h-4 w-4 shrink-0 text-muted-foreground transition-transform',
                        isOpen && 'rotate-180 text-emerald-400',
                      )}
                    />
                  </button>
                  {isOpen && (
                    <div className="px-5 pb-4 text-xs sm:text-sm leading-relaxed text-muted-foreground">
                      {item.a}
                    </div>
                  )}
                </div>
              )
            })}
          </div>
        </div>

        {/* ── 7. Transparency & Responsible Gambling Bar ── */}
        <div className="rounded-xl border border-border/80 bg-muted/30 p-4 flex flex-col sm:flex-row items-start sm:items-center gap-3 text-xs text-muted-foreground">
          <ShieldCheck className="h-5 w-5 text-emerald-500 shrink-0" />
          <p className="leading-relaxed">
            <strong className="text-foreground">100% transparent record:</strong> Every Grade A selection
            is archived publicly after kick-off with its opening odds, closing market line (CLV), and official
            settlement. Encrypted checkout with instant cancellation from your account. Subscribing automatically
            accepts our <Link href="/terms" className="underline hover:text-foreground">Terms</Link> and{' '}
            <Link href="/privacy" className="underline hover:text-foreground">Privacy Policy</Link>. PicklyPro provides
            statistical analysis only and does not accept bets. 18+ only.
          </p>
        </div>

        <Suspense fallback={null}>
          <PricingSearchSync
            onSuccess={() => setWelcomeOpen(true)}
            userId={user?.id}
            refetch={refetch}
          />
        </Suspense>
        <AuthDialog open={authOpen} onOpenChange={setAuthOpen} />
        <ProWelcomeModal
          open={welcomeOpen}
          onOpenChange={setWelcomeOpen}
          isActive={isSubscriber}
          currentPeriodEnd={currentPeriodEnd}
        />
      </div>
    </div>
  )
}
