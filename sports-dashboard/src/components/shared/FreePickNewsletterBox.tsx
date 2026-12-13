'use client'

import { useEffect, useState, type FormEvent } from 'react'
import { CheckCircle2, Loader2, Mail } from 'lucide-react'
import { toast } from 'sonner'
import { subscribeNewsletter, type NewsletterSource } from '@/lib/api'
import { trackFunnelEvent } from '@/lib/analytics'
import { cn } from '@/lib/utils'

const STORAGE_KEY = 'picklypro_newsletter_subscribed'

interface FreePickNewsletterBoxProps {
  source: NewsletterSource
  compact?: boolean
  className?: string
}

export function FreePickNewsletterBox({
  source,
  compact = false,
  className,
}: FreePickNewsletterBoxProps) {
  const [email, setEmail] = useState('')
  const [honeypot, setHoneypot] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [subscribed, setSubscribed] = useState(false)

  useEffect(() => {
    try {
      if (typeof window !== 'undefined' && window.localStorage.getItem(STORAGE_KEY) === '1') {
        setSubscribed(true)
      }
    } catch {
      // Ignore storage access errors in restricted browsers
    }
  }, [])

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const clean = email.trim().toLowerCase()
    if (!clean || !clean.includes('@') || !clean.includes('.')) {
      toast.error('Please enter a valid email address.')
      return
    }
    setSubmitting(true)
    try {
      const res = await subscribeNewsletter(clean, source, honeypot)
      trackFunnelEvent('newsletter_submit', { source }, source)
      setSubscribed(true)
      setEmail('')
      try {
        window.localStorage.setItem(STORAGE_KEY, '1')
      } catch {
        // Ignore storage write errors
      }
      toast.success(res.message || 'Subscribed to PicklyPro Daily Free Pick.')
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Could not subscribe right now.'
      if (msg.includes('400')) {
        toast.error('Please enter a valid email address.')
      } else {
        toast.error('Subscription failed. Please try again in a moment.')
      }
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <section
      aria-label="Daily Free Pick Newsletter"
      className={cn(
        'rounded-xl border border-emerald-500/35 bg-card/80',
        compact ? 'p-4' : 'p-4 sm:p-5',
        className,
      )}
    >
      {subscribed ? (
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-start gap-2.5">
            <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-emerald-500" />
            <div className="space-y-0.5">
              <p className="text-sm font-semibold text-foreground">
                You are on the morning list.
              </p>
              <p className="text-xs leading-relaxed text-muted-foreground">
                Check your inbox tomorrow for 2 free picks and yesterday&apos;s audited Grade A results.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => {
              setSubscribed(false)
              try {
                window.localStorage.removeItem(STORAGE_KEY)
              } catch {
                // Ignore
              }
            }}
            className="self-start rounded-md border border-border px-2.5 py-1 text-xs font-medium text-muted-foreground hover:bg-accent hover:text-foreground transition-colors sm:self-center shrink-0"
          >
            Use another email
          </button>
        </div>
      ) : (
        <div className="space-y-3">
          <div className="space-y-1.5">
            <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-500">
              <Mail className="h-3 w-3" />
              Free Daily Briefing
            </span>
            <h2 className={cn('font-bold tracking-tight text-foreground', compact ? 'text-sm sm:text-base' : 'text-base sm:text-lg')}>
              Get 2 Free Picks + Yesterday&apos;s Audited Grade A Record Every Morning
            </h2>
            <p className="text-xs leading-relaxed text-muted-foreground sm:text-sm">
              One concise morning email with unlocked Grade B/C value reads, top match previews, and verified Grade A settlement stats. No spam, 1-click unsubscribe.
            </p>
          </div>

          <form onSubmit={handleSubmit} className="flex flex-col gap-2 sm:flex-row sm:items-center">
            <input
              type="text"
              name="website"
              value={honeypot}
              onChange={(e) => setHoneypot(e.target.value)}
              tabIndex={-1}
              autoComplete="off"
              aria-hidden="true"
              className="hidden"
            />
            <label htmlFor={`newsletter-email-${source}`} className="sr-only">
              Email address
            </label>
            <input
              id={`newsletter-email-${source}`}
              type="email"
              required
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
              disabled={submitting}
              className="h-10 min-w-0 flex-1 rounded-lg border border-border bg-background px-3 text-sm text-foreground placeholder:text-muted-foreground focus:border-emerald-500 focus:outline-none focus:ring-2 focus:ring-emerald-500/25 disabled:opacity-60"
            />
            <button
              type="submit"
              disabled={submitting}
              className="inline-flex h-10 shrink-0 items-center justify-center gap-1.5 rounded-lg bg-emerald-600 px-4 text-xs font-semibold text-white hover:bg-emerald-500 transition-colors disabled:opacity-60 sm:text-sm"
            >
              {submitting ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Joining...
                </>
              ) : (
                'Send Me Free Picks'
              )}
            </button>
          </form>

          <p className="text-[11px] text-muted-foreground">
            18+ statistical analytics only. Unsubscribe anytime in 1 click.
          </p>
        </div>
      )}
    </section>
  )
}
