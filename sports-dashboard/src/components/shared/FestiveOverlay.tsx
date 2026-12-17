'use client'

import { useSyncExternalStore, type CSSProperties } from 'react'
import { Snowflake } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import {
  FESTIVE_HOLIDAY_ENABLED,
  getFestiveSnowServerSnapshot,
  getFestiveSnowSnapshot,
  subscribeFestiveSnow,
  toggleFestiveSnow,
} from '@/lib/festive'

interface FlakeSpec {
  left: string
  size: number
  opacity: number
  duration: string
  delay: string
  drift: string
}

const FLAKES: FlakeSpec[] = [
  { left: '4%',  size: 3, opacity: 0.34, duration: '14s', delay: '-2s',  drift: '18px' },
  { left: '9%',  size: 4, opacity: 0.28, duration: '18s', delay: '-9s',  drift: '-22px' },
  { left: '14%', size: 2, opacity: 0.42, duration: '12s', delay: '-5s',  drift: '14px' },
  { left: '19%', size: 5, opacity: 0.22, duration: '19s', delay: '-11s', drift: '-16px' },
  { left: '24%', size: 3, opacity: 0.38, duration: '15s', delay: '-1s',  drift: '24px' },
  { left: '29%', size: 2, opacity: 0.30, duration: '13s', delay: '-7s',  drift: '-12px' },
  { left: '34%', size: 4, opacity: 0.26, duration: '17s', delay: '-14s', drift: '20px' },
  { left: '39%', size: 3, opacity: 0.40, duration: '12s', delay: '-3s',  drift: '-18px' },
  { left: '45%', size: 5, opacity: 0.20, duration: '20s', delay: '-8s',  drift: '16px' },
  { left: '50%', size: 2, opacity: 0.44, duration: '11s', delay: '-4s',  drift: '-14px' },
  { left: '55%', size: 4, opacity: 0.28, duration: '16s', delay: '-12s', drift: '22px' },
  { left: '60%', size: 3, opacity: 0.36, duration: '14s', delay: '-6s',  drift: '-20px' },
  { left: '65%', size: 2, opacity: 0.32, duration: '13s', delay: '-10s', drift: '15px' },
  { left: '70%', size: 4, opacity: 0.25, duration: '18s', delay: '-15s', drift: '-16px' },
  { left: '75%', size: 3, opacity: 0.42, duration: '12s', delay: '-2s',  drift: '19px' },
  { left: '80%', size: 5, opacity: 0.22, duration: '19s', delay: '-13s', drift: '-22px' },
  { left: '85%', size: 2, opacity: 0.38, duration: '13s', delay: '-7s',  drift: '14px' },
  { left: '90%', size: 4, opacity: 0.30, duration: '16s', delay: '-4s',  drift: '-18px' },
  { left: '95%', size: 3, opacity: 0.35, duration: '15s', delay: '-9s',  drift: '16px' },
  { left: '12%', size: 3, opacity: 0.24, duration: '17s', delay: '-16s', drift: '-15px' },
  { left: '48%', size: 3, opacity: 0.26, duration: '18s', delay: '-13s', drift: '20px' },
  { left: '82%', size: 3, opacity: 0.28, duration: '15s', delay: '-11s', drift: '-14px' },
]

export function FestiveOverlay() {
  const snowEnabled = useSyncExternalStore(
    subscribeFestiveSnow,
    getFestiveSnowSnapshot,
    getFestiveSnowServerSnapshot,
  )

  if (!FESTIVE_HOLIDAY_ENABLED || !snowEnabled) return null

  return (
    <div
      aria-hidden="true"
      data-testid="festive-snow-overlay"
      className="pointer-events-none fixed inset-0 z-40 overflow-hidden"
    >
      {FLAKES.map((f, idx) => (
        <span
          key={idx}
          className="festive-snowflake"
          style={
            {
              left: f.left,
              width: `${f.size}px`,
              height: `${f.size}px`,
              opacity: f.opacity,
              animationDuration: f.duration,
              animationDelay: f.delay,
              '--snow-drift': f.drift,
            } as CSSProperties
          }
        />
      ))}
    </div>
  )
}

export function FestiveSnowToggleButton({ className }: { className?: string }) {
  const snowEnabled = useSyncExternalStore(
    subscribeFestiveSnow,
    getFestiveSnowSnapshot,
    getFestiveSnowServerSnapshot,
  )

  if (!FESTIVE_HOLIDAY_ENABLED) return null

  return (
    <Button
      type="button"
      variant="ghost"
      size="icon"
      onClick={toggleFestiveSnow}
      aria-label={snowEnabled ? 'Pause holiday snow' : 'Enable holiday snow'}
      title={snowEnabled ? 'Pause holiday snow' : 'Enable holiday snow'}
      className={cn(
        'h-8 w-8 shrink-0 transition-colors',
        snowEnabled
          ? 'text-sky-300 hover:bg-sky-500/15 hover:text-sky-200'
          : 'text-muted-foreground hover:text-foreground',
        className,
      )}
    >
      <Snowflake className={cn('h-4 w-4', snowEnabled && 'drop-shadow-[0_0_6px_rgba(125,211,252,0.65)]')} />
    </Button>
  )
}
