// ============================================================================
// Pricing Page – Free + Pro Weekly ($6.99/wk) + Pro Monthly ($19.99/mo)
// + 3-Month Season Pass ($44.99/3 mo — Save 50% vs weekly)
// ============================================================================
'use client'

import { Suspense, useEffect, useState } from 'react'
import { useSearchParams, useRouter } from 'next/navigation'
import { useQueryClient } from '@tanstack/react-query'
import { Check, Crown, Flame, Loader2, Lock, ShieldCheck, Sparkles, Zap } from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { AuthDialog } from '@/components/auth/AuthDialog'
import { useAuthStore } from '@/store/authStore'
import { useSubscription } from '@/hooks/useSubscription'
import * as api from '@/lib/api'

const FREE_FEATURES = [
  'All Grade B & C analyses across 8 sports',
  'Daily AI editorial match previews (/analysis)',
  'Bookmaker lines, form, H2H & 3-row O/U preview',
  'Full settled archive of ALL Grade A picks',
  'Saved Matches (Watchlist) + My Picks auto-settlement',
]

const PRO_WEEKLY_FEATURES = [
  'Everything in Free',
  'All Grade A picks before kick-off (TOP + Lines & Totals)',
  'Full 10-match & H2H line-coverage tables',
  'Live 3h Smart Money Dropping Odds (≥10% drops)',
  'Full AI Decision Manager reasoning & trap-risk',
  'Weekend Slip & quarter-Kelly stake sizing',
  'Flexible weekend trial — cancel in 1 click',
]

const PRO_MONTHLY_FEATURES = [
  'Everything in Pro Weekly',
  'Pay 34% less than weekly ($4.61/wk vs $6.99/wk)',
  'Save over $10 every month vs weekly billing',
  'Uninterrupted coverage across all 8 sports',
  'Cancel or switch anytime in Stripe Portal',
]

const PRO_QUARTERLY_FEATURES = [
  'Everything in Pro Monthly for 3 full months',
  'Half the price of weekly ($3.46/wk — save 50%)',
  'Only $15.00/month billed as $44.99 every 3 months',
  'Covers full Champions League, NBA, NHL & Slam swings',
  'Priority access to new markets & Telegram Pro alerts',
  'No 12-month lock-in — cancel anytime in 1 click',
]

const COMPARISON_ROWS: { feature: string; free: string; pro: string }[] = [
  { feature: 'Daily schedule, odds & 8 sports coverage', free: 'Full access', pro: 'Full access' },
  { feature: 'Top Picks — Grade A before kick-off', free: 'Settled archive only', pro: 'Live before kick-off + stake % & floor odds' },
  { feature: 'Lines & Totals (O/U, BTTS, Sets O/U)', free: 'Grade B & C + 3-row table preview', pro: 'Grade A + full 10-match & H2H coverage tables' },
  { feature: 'Dropping Odds & Smart Money (≥10% drops)', free: 'Standard drops & full history', pro: 'Live 3h Smart Money alerts + Pickly pick overlap' },
  { feature: 'AI Decision Manager (Gemini 4 / Decision 1)', free: 'Headline verdict & short preview', pro: 'Full reasoning, trap-risk & conviction breakdown' },
  { feature: 'Saved Matches (Watchlist) & My Picks tracker', free: 'Included + 3× daily settlement', pro: 'Unlimited + full coupon ROI analytics' },
  { feature: 'Weekend Slip & Fan Favourites', free: 'Public settled history', pro: 'Live picks & weekend coupon before kick-off' },
  { feature: 'AI Newsroom match previews (/analysis)', free: '100% Free', pro: '100% Free + unlocked Grade A boxes' },
]

export default function PricingPage() {
  return (
    <Suspense fallback={null}>
      <PricingContent />
    </Suspense>
  )
}

function PricingContent() {
  const searchParams = useSearchParams()
  const router = useRouter()
  const queryClient = useQueryClient()
  const user = useAuthStore((s) => s.user)
  const { isSubscriber, currentPeriodEnd, refetch } = useSubscription()
  const [authOpen, setAuthOpen] = useState(false)
  const [loadingPlan, setLoadingPlan] = useState<'weekly' | 'monthly' | 'quarterly' | 'portal' | null>(null)

  // Handle Stripe redirect result
  useEffect(() => {
    if (searchParams.get('success')) {
      let cancelled = false
      const syncNow = async () => {
        try {
          const fresh = await api.getSubscriptionStatus(true)
          if (!cancelled) {
            queryClient.setQueryData(['subscription', user?.id ?? 'anon'], fresh)
            toast.success(
              fresh.active
                ? 'Subscription active. All Grade A picks unlocked.'
                : 'Payment received. Activating Grade A access…'
            )
          }
        } catch {
          if (!cancelled) {
            toast.success('Payment completed. Refreshing your subscription…')
          }
        }
        if (!cancelled) {
          queryClient.invalidateQueries({ queryKey: ['subscription'] })
          queryClient.invalidateQueries({ queryKey: ['matches'] })
          queryClient.invalidateQueries({ queryKey: ['top'] })
          queryClient.invalidateQueries({ queryKey: ['totals'] })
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
  }, [searchParams, queryClient, refetch, router, user?.id])

  const handleSubscribe = async (plan: 'weekly' | 'monthly' | 'quarterly') => {
    if (!user) {
      setAuthOpen(true)
      return
    }
    setLoadingPlan(plan)
    try {
      const { url } = await api.createCheckoutSession(user.email ?? undefined, plan)
      if (url) {
        window.location.href = url
      } else {
        toast.error('Couldn’t start checkout. Please try again.')
      }
    } catch (err) {
      const raw = err instanceof Error ? err.message : ''
      if (raw.includes('503') || raw.toLowerCase().includes('not configured')) {
        toast.error('Stripe checkout is being finalized on the server. Please try again shortly.')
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
    <div className="mx-auto max-w-7xl px-4 py-8 sm:py-10">
      {/* Hero */}
      <div className="text-center mb-10">
        <Badge variant="secondary" className="mb-3 gap-1">
          <Sparkles className="h-3.5 w-3.5" /> Pickly Pro Analytics
        </Badge>
        <h1 className="text-3xl sm:text-4xl font-bold tracking-tight">
          Sharper lines. Verified record. Zero hype.
        </h1>
        <p className="mt-3 text-muted-foreground max-w-2xl mx-auto text-sm sm:text-base">
          Test Pickly Pro with a <strong>$6.99/week</strong> pass, save <strong>34%</strong> on{' '}
          <strong>Monthly ($19.99/mo)</strong>, or cut your weekly cost in half with the{' '}
          <strong>3-Month Season Pass ($44.99 — $3.46/week)</strong>.
        </p>
      </div>

      {/* 4-tier pricing grid */}
      <div className="grid gap-5 md:grid-cols-2 xl:grid-cols-4">
        {/* 1. Free plan */}
        <Card className="p-5 flex flex-col">
          <div className="mb-4">
            <h2 className="text-lg font-semibold">Free</h2>
            <p className="text-xs text-muted-foreground">No card required</p>
          </div>
          <div className="mb-5">
            <div className="flex items-baseline gap-1">
              <span className="text-3xl font-bold">$0</span>
              <span className="text-xs text-muted-foreground">forever</span>
            </div>
            <p className="text-xs text-muted-foreground mt-1">
              Audit our public record before paying a cent
            </p>
          </div>
          <ul className="space-y-2 flex-1">
            {FREE_FEATURES.map((f) => (
              <li key={f} className="flex items-start gap-2 text-xs sm:text-sm">
                <Check className="h-4 w-4 text-emerald-500 shrink-0 mt-0.5" />
                <span>{f}</span>
              </li>
            ))}
          </ul>
          <Button variant="outline" className="mt-6 w-full" disabled>
            {isSubscriber ? 'Included in Pro' : 'Your current plan'}
          </Button>
        </Card>

        {/* 2. Pro Weekly — Weekend Pass */}
        <Card className="p-5 flex flex-col relative border-border">
          <div className="absolute -top-3 left-5">
            <Badge variant="secondary" className="gap-1 border border-border bg-background text-foreground">
              <Zap className="h-3 w-3 text-amber-500" /> Weekend Pass
            </Badge>
          </div>
          <div className="mb-4">
            <h2 className="text-lg font-semibold">Pro Weekly</h2>
            <p className="text-xs text-muted-foreground">Try Pickly Pro with minimal commitment</p>
          </div>
          <div className="mb-5">
            <div className="flex items-baseline gap-1">
              <span className="text-3xl font-bold">$6.99</span>
              <span className="text-xs text-muted-foreground">/week</span>
            </div>
            <p className="text-xs text-muted-foreground mt-1">
              ~$30.29/mo if billed every week · cancel anytime
            </p>
          </div>
          <ul className="space-y-2 flex-1">
            {PRO_WEEKLY_FEATURES.map((f) => (
              <li key={f} className="flex items-start gap-2 text-xs sm:text-sm">
                <Check className="h-4 w-4 text-emerald-500 shrink-0 mt-0.5" />
                <span>{f}</span>
              </li>
            ))}
          </ul>

          {isSubscriber ? (
            <div className="mt-6 space-y-2">
              <Button className="w-full gap-1.5" variant="outline" disabled>
                <Crown className="h-4 w-4 text-amber-500" /> Pro active
              </Button>
              <Button
                variant="ghost"
                size="sm"
                className="w-full text-xs"
                onClick={handleManage}
                disabled={loadingPlan !== null}
              >
                {loadingPlan === 'portal' ? <Loader2 className="h-3.5 w-3.5 animate-spin mr-1.5" /> : null}
                Manage or cancel subscription
              </Button>
            </div>
          ) : (
            <Button
              variant="outline"
              className="mt-6 w-full gap-1.5"
              onClick={() => handleSubscribe('weekly')}
              disabled={loadingPlan !== null}
            >
              {loadingPlan === 'weekly' ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Lock className="h-4 w-4" />
              )}
              {user ? 'Start Weekly – $6.99/wk' : 'Sign in for Weekly'}
            </Button>
          )}
        </Card>

        {/* 3. Pro Monthly — Save 34% vs Weekly */}
        <Card className="p-5 flex flex-col relative border-primary/40 ring-1 ring-primary/15">
          <div className="absolute -top-3 left-5">
            <Badge variant="secondary" className="gap-1 border border-primary/40 bg-background text-primary">
              <Flame className="h-3 w-3" /> Popular · Save 34%
            </Badge>
          </div>
          <div className="mb-4">
            <h2 className="text-lg font-semibold">Pro Monthly</h2>
            <p className="text-xs text-muted-foreground">Pay 34% less than weekly billing</p>
          </div>
          <div className="mb-5">
            <div className="flex items-baseline gap-2">
              <span className="text-3xl font-bold">$19.99</span>
              <span className="text-xs text-muted-foreground">/month</span>
              <span className="text-xs line-through text-muted-foreground/70 tabular-nums">$30.29</span>
            </div>
            <p className="text-xs text-emerald-600 dark:text-emerald-400 font-medium mt-1">
              $4.61/week vs $6.99/wk · save $10+/month
            </p>
          </div>
          <ul className="space-y-2 flex-1">
            {PRO_MONTHLY_FEATURES.map((f) => (
              <li key={f} className="flex items-start gap-2 text-xs sm:text-sm">
                <Check className="h-4 w-4 text-emerald-500 shrink-0 mt-0.5" />
                <span>{f}</span>
              </li>
            ))}
          </ul>

          {isSubscriber ? (
            <div className="mt-6 space-y-1.5">
              <Button className="w-full gap-1.5" variant="outline" disabled>
                <Crown className="h-4 w-4 text-amber-500" /> Pro active
              </Button>
            </div>
          ) : (
            <Button
              variant="outline"
              className="mt-6 w-full gap-1.5 border-primary/50 text-primary hover:bg-primary/10"
              onClick={() => handleSubscribe('monthly')}
              disabled={loadingPlan !== null}
            >
              {loadingPlan === 'monthly' ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Crown className="h-4 w-4" />
              )}
              {user ? 'Get Monthly – $19.99/mo' : 'Sign in for Monthly'}
            </Button>
          )}
        </Card>

        {/* 4. Pro 3-Month Season Pass — Best Value (Save 50%) */}
        <Card className="p-5 flex flex-col relative border-primary ring-2 ring-primary/30 shadow-md bg-gradient-to-b from-primary/[0.05] to-card">
          <div className="absolute -top-3 left-5">
            <Badge className="gap-1 bg-primary text-primary-foreground shadow-xs">
              <Crown className="h-3 w-3" /> Best Value · Save 50%
            </Badge>
          </div>
          <div className="mb-4">
            <h2 className="text-lg font-semibold">3-Month Season Pass</h2>
            <p className="text-xs text-muted-foreground">Half the weekly price · no 1-year lock-in</p>
          </div>
          <div className="mb-5">
            <div className="flex items-baseline gap-2">
              <span className="text-3xl font-bold">$44.99</span>
              <span className="text-xs text-muted-foreground">/3 months</span>
              <span className="text-xs line-through text-muted-foreground/70 tabular-nums">$90.87</span>
            </div>
            <p className="text-xs text-emerald-600 dark:text-emerald-400 font-semibold mt-1">
              $15.00/mo ($3.46/week) · save $45+ vs weekly
            </p>
          </div>
          <ul className="space-y-2 flex-1">
            {PRO_QUARTERLY_FEATURES.map((f) => (
              <li key={f} className="flex items-start gap-2 text-xs sm:text-sm">
                <Check className="h-4 w-4 text-emerald-500 shrink-0 mt-0.5" />
                <span>{f}</span>
              </li>
            ))}
          </ul>

          {isSubscriber ? (
            <div className="mt-6 space-y-1.5">
              <Button className="w-full gap-1.5" disabled>
                <Crown className="h-4 w-4" /> Pro active
              </Button>
              {currentPeriodEnd && (
                <p className="text-[11px] text-center text-muted-foreground">
                  Renews {new Date(currentPeriodEnd).toLocaleDateString('en-GB')}
                </p>
              )}
            </div>
          ) : (
            <Button
              className="mt-6 w-full gap-1.5 bg-gradient-to-r from-emerald-600 to-teal-500 text-white hover:from-emerald-500 hover:to-teal-400"
              onClick={() => handleSubscribe('quarterly')}
              disabled={loadingPlan !== null}
            >
              {loadingPlan === 'quarterly' ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Crown className="h-4 w-4" />
              )}
              {user ? 'Get 3-Month Pass – $44.99' : 'Sign in for Season Pass'}
            </Button>
          )}
        </Card>
      </div>

      {/* Feature comparison matrix */}
      <div className="mt-10">
        <h2 className="text-lg font-semibold mb-3">Free vs Pickly Pro — side by side</h2>
        <div className="overflow-x-auto rounded-xl border bg-card">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b bg-muted/40 text-left text-xs uppercase tracking-wide text-muted-foreground">
                <th className="px-4 py-3 font-semibold">Feature</th>
                <th className="px-4 py-3 font-semibold">Free ($0)</th>
                <th className="px-4 py-3 font-semibold text-emerald-500">Pickly Pro (from $3.46/wk)</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {COMPARISON_ROWS.map((row) => (
                <tr key={row.feature} className="hover:bg-muted/20 transition-colors">
                  <td className="px-4 py-3 font-medium">{row.feature}</td>
                  <td className="px-4 py-3 text-muted-foreground">{row.free}</td>
                  <td className="px-4 py-3 font-medium text-foreground">
                    <span className="inline-flex items-center gap-1.5">
                      <Check className="h-3.5 w-3.5 shrink-0 text-emerald-500" />
                      {row.pro}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Transparency bar */}
      <div className="mt-8 rounded-xl border bg-muted/30 p-4 flex flex-col sm:flex-row items-start sm:items-center gap-3 text-xs text-muted-foreground">
        <ShieldCheck className="h-5 w-5 text-emerald-500 shrink-0" />
        <p className="leading-relaxed">
          <strong className="text-foreground">100% transparent record:</strong> Every Grade A selection
          is archived publicly after kick-off with its opening odds, Pinnacle closing line (CLV), and official
          settlement. Secure payments via Stripe; cancel anytime from your account. Pickly provides statistical
          analysis only and does not accept bets. 18+ only.
        </p>
      </div>

      <AuthDialog open={authOpen} onOpenChange={setAuthOpen} />
    </div>
  )
}
