// ============================================================================
// Pricing Page – Free + Pro Weekly ($6.99/wk) + Pro Monthly ($19.99/mo)
// ============================================================================
'use client'

import { Suspense, useEffect, useState } from 'react'
import { useSearchParams, useRouter } from 'next/navigation'
import { useQueryClient } from '@tanstack/react-query'
import { Check, Crown, Loader2, Lock, ShieldCheck, Sparkles, Zap } from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { AuthDialog } from '@/components/auth/AuthDialog'
import { useAuthStore } from '@/store/authStore'
import { useSubscription } from '@/hooks/useSubscription'
import * as api from '@/lib/api'

const FREE_FEATURES = [
  'All Grade B & C analyses across every sport',
  'Daily AI editorial match previews & injury briefings',
  'Bookmaker lines, form, H2H & live line-up alerts',
  'Public settled archive of ALL Grade A picks (full transparency)',
  'My Picks coupon tracker with 3x daily auto-settlement',
]

const PRO_WEEKLY_FEATURES = [
  'Everything in Free',
  'All Grade A picks before kick-off (TOP + Lines & Totals)',
  'Full Over/Under, BTTS & Sets O/U line-coverage tables (H2H + Last 10)',
  'AI Decision Manager calibrated risk & conviction ratings',
  'Expected value (EV), quarter-Kelly stake & "Don\'t bet below" floor',
  'Weekend Slip & live 3-hour Dropping Odds value signals',
  'Flexible weekend pass: cancel anytime in 1 click',
]

const PRO_MONTHLY_FEATURES = [
  'Everything in Pro Weekly, billed once per month',
  'Effective price $4.65/week (save 33% vs weekly billing)',
  'Uninterrupted access through Champions League, NBA, NHL & Grand Slams',
  'Priority access to new markets & Telegram Pro alerts as they roll out',
  'Cancel or switch anytime via Stripe Customer Portal',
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
  const [loadingPlan, setLoadingPlan] = useState<'weekly' | 'monthly' | 'portal' | null>(null)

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

  const handleSubscribe = async (plan: 'weekly' | 'monthly') => {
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
    <div className="mx-auto max-w-6xl px-4 py-10">
      {/* Hero */}
      <div className="text-center mb-10">
        <Badge variant="secondary" className="mb-3 gap-1">
          <Sparkles className="h-3.5 w-3.5" /> Pickly Pro Analytics
        </Badge>
        <h1 className="text-3xl sm:text-4xl font-bold tracking-tight">
          Sharper lines. Verified record. Zero hype.
        </h1>
        <p className="mt-3 text-muted-foreground max-w-2xl mx-auto text-sm sm:text-base">
          Start with a flexible <strong>$6.99/week Weekend Pass</strong> or lock in{' '}
          <strong>$19.99/month</strong> (save 33%). Every settled Grade A pick stays public
          so you can audit our hit rate and CLV before paying a cent.
        </p>
      </div>

      {/* 3-tier pricing grid */}
      <div className="grid gap-6 lg:grid-cols-3">
        {/* Free plan */}
        <Card className="p-6 flex flex-col">
          <div className="mb-4">
            <h2 className="text-lg font-semibold">Free</h2>
            <p className="text-sm text-muted-foreground">No card required</p>
          </div>
          <div className="mb-6">
            <span className="text-3xl font-bold">$0</span>
            <span className="text-muted-foreground"> forever</span>
          </div>
          <ul className="space-y-2.5 flex-1">
            {FREE_FEATURES.map((f) => (
              <li key={f} className="flex items-start gap-2 text-sm">
                <Check className="h-4 w-4 text-emerald-500 shrink-0 mt-0.5" />
                <span>{f}</span>
              </li>
            ))}
          </ul>
          <Button variant="outline" className="mt-6 w-full" disabled>
            {isSubscriber ? 'Included in Pro' : 'Your current plan'}
          </Button>
        </Card>

        {/* Pro Weekly — Weekend Pass */}
        <Card className="p-6 flex flex-col relative border-primary/40 ring-1 ring-primary/15">
          <div className="absolute -top-3 left-6">
            <Badge variant="secondary" className="gap-1 border border-primary/30 bg-background text-primary">
              <Zap className="h-3.5 w-3.5" /> Weekend Pass
            </Badge>
          </div>
          <div className="mb-4">
            <h2 className="text-lg font-semibold">Pro Weekly</h2>
            <p className="text-sm text-muted-foreground">Try Pickly Pro with minimal commitment</p>
          </div>
          <div className="mb-6">
            <span className="text-3xl font-bold">$6.99</span>
            <span className="text-muted-foreground">/week</span>
            <p className="text-xs text-muted-foreground mt-0.5">Billed weekly · cancel anytime in 1 click</p>
          </div>
          <ul className="space-y-2.5 flex-1">
            {PRO_WEEKLY_FEATURES.map((f) => (
              <li key={f} className="flex items-start gap-2 text-sm">
                <Check className="h-4 w-4 text-emerald-500 shrink-0 mt-0.5" />
                <span>{f}</span>
              </li>
            ))}
          </ul>

          {isSubscriber ? (
            <div className="mt-6 space-y-2">
              <Button className="w-full gap-1.5" disabled>
                <Crown className="h-4 w-4" /> Pro active
              </Button>
              <Button
                variant="outline"
                className="w-full"
                onClick={handleManage}
                disabled={loadingPlan !== null}
              >
                {loadingPlan === 'portal' ? <Loader2 className="h-4 w-4 animate-spin mr-1.5" /> : null}
                Manage or cancel subscription
              </Button>
            </div>
          ) : (
            <Button
              variant="outline"
              className="mt-6 w-full gap-1.5 border-primary/50 hover:bg-primary/5"
              onClick={() => handleSubscribe('weekly')}
              disabled={loadingPlan !== null}
            >
              {loadingPlan === 'weekly' ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Lock className="h-4 w-4" />
              )}
              {user ? 'Start Weekly – $6.99/wk' : 'Sign in for Weekly Pass'}
            </Button>
          )}
        </Card>

        {/* Pro Monthly — Best Value */}
        <Card className="p-6 flex flex-col relative border-primary ring-2 ring-primary/25 shadow-md">
          <div className="absolute -top-3 left-6">
            <Badge className="gap-1 bg-primary text-primary-foreground">
              <Crown className="h-3.5 w-3.5" /> Best Value · Save 33%
            </Badge>
          </div>
          <div className="mb-4">
            <h2 className="text-lg font-semibold flex items-center gap-1.5">
              Pro Monthly
            </h2>
            <p className="text-sm text-muted-foreground">For regular bettors following full slates</p>
          </div>
          <div className="mb-6">
            <span className="text-3xl font-bold">$19.99</span>
            <span className="text-muted-foreground">/month</span>
            <p className="text-xs text-emerald-600 dark:text-emerald-400 font-medium mt-0.5">
              Just $4.65/week · billed monthly
            </p>
          </div>
          <ul className="space-y-2.5 flex-1">
            {PRO_MONTHLY_FEATURES.map((f) => (
              <li key={f} className="flex items-start gap-2 text-sm">
                <Check className="h-4 w-4 text-emerald-500 shrink-0 mt-0.5" />
                <span>{f}</span>
              </li>
            ))}
          </ul>

          {isSubscriber ? (
            <div className="mt-6 space-y-2">
              <Button className="w-full gap-1.5" disabled>
                <Crown className="h-4 w-4" /> Pro active
              </Button>
              {currentPeriodEnd && (
                <p className="text-xs text-center text-muted-foreground">
                  Renews {new Date(currentPeriodEnd).toLocaleDateString('en-GB')}
                </p>
              )}
            </div>
          ) : (
            <Button
              className="mt-6 w-full gap-1.5"
              onClick={() => handleSubscribe('monthly')}
              disabled={loadingPlan !== null}
            >
              {loadingPlan === 'monthly' ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Crown className="h-4 w-4" />
              )}
              {user ? 'Get Pro Monthly – $19.99/mo' : 'Sign in for Pro Monthly'}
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
                <th className="px-4 py-3 font-semibold text-emerald-500">Pickly Pro ($6.99/wk or $19.99/mo)</th>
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
