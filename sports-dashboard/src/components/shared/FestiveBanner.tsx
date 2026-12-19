'use client'

import { useSyncExternalStore } from 'react'
import Link from 'next/link'
import { Copy, Crown, Snowflake, X } from 'lucide-react'
import { toast } from 'sonner'
import { useSubscription } from '@/hooks/useSubscription'
import {
  FESTIVE_HOLIDAY_ENABLED,
  HOLIDAY_PROMO,
  dismissFestiveBanner,
  getFestiveBannerDismissedServerSnapshot,
  getFestiveBannerDismissedSnapshot,
  isHolidayPromoActive,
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

  const promoActive = isHolidayPromoActive()

  const handleCopyCode = () => {
    try {
      void navigator.clipboard.writeText(HOLIDAY_PROMO.code)
      toast.success(`Copied ${HOLIDAY_PROMO.code} (50% off until ${HOLIDAY_PROMO.validUntilLabel})`)
    } catch {
      toast.info(`Use code ${HOLIDAY_PROMO.code} at checkout for 50% off`)
    }
  }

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
            <span className="font-semibold text-amber-300">Holiday Offer (-50%):</span>{' '}
            {promoActive ? (
              <span>
                Use code <strong className="font-mono text-amber-200">{HOLIDAY_PROMO.code}</strong> for 50% off any PicklyPro Pass until {HOLIDAY_PROMO.validUntilLabel}.
              </span>
            ) : (
              <span>
                Merry Christmas from PicklyPro! Boxing Day Football, NBA Christmas Day &amp; NHL Winter Slate tracked live.
              </span>
            )}
          </p>
        </div>

        <div className="flex shrink-0 items-center gap-1.5">
          {promoActive && !isSubscriber && (
            <>
              <button
                type="button"
                onClick={handleCopyCode}
                className="hidden md:inline-flex items-center gap-1 rounded-full border border-white/20 bg-white/10 px-2.5 py-0.5 font-mono text-[11px] font-bold text-amber-200 hover:bg-white/20 transition-colors"
                title="Copy promo code HOLIDAY50"
              >
                <Copy className="h-3 w-3" />
                {HOLIDAY_PROMO.code}
              </button>
              <Link
                href={`/pricing?promo=${HOLIDAY_PROMO.code}`}
                className="hidden sm:inline-flex items-center gap-1 rounded-full border border-amber-300/40 bg-amber-400/20 px-2.5 py-0.5 text-[11px] font-semibold text-amber-200 hover:bg-amber-400/30 transition-colors"
              >
                <Crown className="h-3 w-3 text-amber-300" />
                Claim -50%
              </Link>
            </>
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
