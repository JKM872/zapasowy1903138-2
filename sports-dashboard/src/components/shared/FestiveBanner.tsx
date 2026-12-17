'use client'

import { useSyncExternalStore } from 'react'
import Link from 'next/link'
import { Crown, Snowflake, X } from 'lucide-react'
import { useSubscription } from '@/hooks/useSubscription'
import {
  FESTIVE_HOLIDAY_ENABLED,
  dismissFestiveBanner,
  getFestiveBannerDismissedServerSnapshot,
  getFestiveBannerDismissedSnapshot,
  subscribeFestiveBanner,
} from '@/lib/festive'

export function FestiveBanner() {
  const dismissed = useSyncExternalStore(
    subscribeFestiveBanner,
    getFestiveBannerDismissedSnapshot,
    getFestiveBannerDismissedServerSnapshot,
  )
  const { isSubscriber } = useSubscription()

  if (!FESTIVE_HOLIDAY_ENABLED || dismissed) return null

  return (
    <div
      role="region"
      aria-label="Holiday Greeting"
      className="relative border-b border-amber-400/25 bg-gradient-to-r from-emerald-950 via-slate-900 to-rose-950/90 px-3 py-1.5 text-zinc-100 sm:px-5"
    >
      <div className="mx-auto flex max-w-[1700px] items-center justify-between gap-2 text-[11px] sm:text-xs">
        <div className="flex min-w-0 flex-1 items-center gap-2">
          <Snowflake className="h-3.5 w-3.5 shrink-0 text-amber-300" aria-hidden="true" />
          <p className="min-w-0 leading-snug text-zinc-100/95">
            <span className="font-semibold text-amber-300">Holiday Edition:</span>{' '}
            <span>
              Merry Christmas from PicklyPro! Boxing Day Football, NBA Christmas Day &amp; NHL Winter Slate tracked live.
            </span>
          </p>
        </div>

        <div className="flex shrink-0 items-center gap-1.5">
          {!isSubscriber && (
            <Link
              href="/pricing"
              className="hidden sm:inline-flex items-center gap-1 rounded-full border border-amber-300/40 bg-amber-400/15 px-2.5 py-0.5 text-[11px] font-semibold text-amber-200 hover:bg-amber-400/25 transition-colors"
            >
              <Crown className="h-3 w-3 text-amber-300" />
              Holiday Pass
            </Link>
          )}
          <button
            type="button"
            onClick={dismissFestiveBanner}
            aria-label="Dismiss holiday banner"
            className="inline-flex h-6 w-6 items-center justify-center rounded-md text-zinc-300 hover:bg-white/10 hover:text-white transition-colors"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>
    </div>
  )
}
