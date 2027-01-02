// ============================================================================
// PicklyLogo – custom geometric SVG emblem ("P" + verified signal check)
// ============================================================================
import { useId } from 'react'
import { cn } from '@/lib/utils'
import { FESTIVE_HOLIDAY_ENABLED } from '@/lib/festive'

interface MarkProps {
  className?: string
}

/** Standalone Pickly emblem — crisp from 16px favicon to 48px hero. */
export function PicklyMark({ className }: MarkProps) {
  const gradId = useId()
  const hatGradId = useId()
  return (
    <svg
      viewBox="0 0 36 36"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={cn('h-7 w-7 shrink-0', FESTIVE_HOLIDAY_ENABLED && 'overflow-visible', className)}
      aria-hidden="true"
    >
      <defs>
        <linearGradient id={gradId} x1="4" y1="2" x2="32" y2="34" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#34d399" />
          <stop offset="55%" stopColor="#10b981" />
          <stop offset="100%" stopColor="#047857" />
        </linearGradient>
        {FESTIVE_HOLIDAY_ENABLED && (
          <linearGradient id={hatGradId} x1="0" y1="-8" x2="22" y2="9" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor="#fb7185" />
            <stop offset="45%" stopColor="#e11d48" />
            <stop offset="100%" stopColor="#9f1239" />
          </linearGradient>
        )}
      </defs>
      {/* Emblem container */}
      <rect x="1.5" y="1.5" width="33" height="33" rx="9" fill={`url(#${gradId})`} />
      <rect
        x="2"
        y="2"
        width="32"
        height="32"
        rx="8.5"
        stroke={FESTIVE_HOLIDAY_ENABLED ? '#fbbf24' : 'white'}
        strokeOpacity={FESTIVE_HOLIDAY_ENABLED ? '0.45' : '0.22'}
        strokeWidth="1"
      />
      {/* Bold geometric "P" stem + bowl */}
      <path
        d="M11 26.5V10.5H19.2C22.9 10.5 25.4 12.65 25.4 15.9C25.4 19.15 22.9 21.3 19.2 21.3H14.8V26.5H11ZM14.8 18.1H18.8C20.5 18.1 21.55 17.25 21.55 15.9C21.55 14.55 20.5 13.7 18.8 13.7H14.8V18.1Z"
        fill="#06221a"
      />
      {/* Verified signal check-spark accent on lower right */}
      <path
        d="M18.6 24.4L21.1 26.8L26.8 20.9"
        stroke="white"
        strokeWidth="2.6"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      {/* Festive Santa hat perched cleanly on top-left corner */}
      {FESTIVE_HOLIDAY_ENABLED && (
        <g transform="translate(-3.5, -5.5) rotate(-14 12 10)">
          <path
            d="M3.5 11.2C5.2 4.6 11.2 1.2 18.5 3.6C16.2 5.4 15.6 7.5 17.8 9.2L3.5 11.2Z"
            fill={`url(#${hatGradId})`}
          />
          <rect x="2.2" y="9.2" width="16.2" height="3.8" rx="1.9" fill="#f8fafc" />
          <circle cx="19.6" cy="4.2" r="2.3" fill="#ffffff" />
        </g>
      )}
    </svg>
  )
}

interface LogoProps {
  showTagline?: boolean
  compactMobile?: boolean
  className?: string
}

/** PicklyPro emblem + wordmark lockup. */
export function PicklyLogo({ showTagline = false, compactMobile = false, className }: LogoProps) {
  return (
    <span className={cn('inline-flex items-center whitespace-nowrap font-bold', compactMobile ? 'gap-1.5 sm:gap-2' : 'gap-2', className)}>
      <PicklyMark className={compactMobile ? 'h-6 w-6 sm:h-7 sm:w-7' : 'h-7 w-7'} />
      <span className="flex flex-col leading-none">
        <span className={cn('font-display font-extrabold tracking-tight text-foreground', compactMobile ? 'text-[15px] sm:text-[17px]' : 'text-[17px]')}>
          Pickly<span className="text-emerald-500 dark:text-sky-400">Pro</span>
        </span>
        {showTagline && (
          <span
            className={cn(
              'text-[10px] font-normal text-muted-foreground',
              compactMobile ? 'hidden 2xl:block' : 'block',
            )}
          >
            picks with results
          </span>
        )}
      </span>
    </span>
  )
}
