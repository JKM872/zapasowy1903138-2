// ============================================================================
// ProWelcomeModal – High-impact celebration overlay after Pro checkout
// ============================================================================
'use client'

import { useEffect, useRef } from 'react'
import Link from 'next/link'
import {
  ArrowRight, CheckCircle2, Crown, Flame, Layers, Loader2, Sparkles, Star, Ticket,
} from 'lucide-react'
import {
  Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle,
} from '@/components/ui/dialog'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { PicklyMark } from '@/components/shared/PicklyLogo'

interface Props {
  open: boolean
  onOpenChange: (open: boolean) => void
  isActive: boolean
  currentPeriodEnd?: string | null
}

const LAUNCH_CARDS = [
  {
    href: '/top',
    title: 'Grade A Top Picks',
    desc: 'Highest-conviction live plays with floor odds & Kelly stake %.',
    icon: Star,
    accent: 'text-emerald-400 bg-emerald-500/15 border-emerald-500/30',
  },
  {
    href: '/dropping-odds',
    title: 'Smart Money ≥10%',
    desc: 'Sharp market drops tracked live every 3 hours.',
    icon: Flame,
    accent: 'text-amber-400 bg-amber-500/15 border-amber-500/30',
  },
  {
    href: '/totals',
    title: 'Full 10-Match Totals',
    desc: 'Every O/U, BTTS & H2H hit table unlocked.',
    icon: Layers,
    accent: 'text-sky-400 bg-sky-500/15 border-sky-500/30',
  },
  {
    href: '/my-bets',
    title: 'My Picks Tracker',
    desc: 'Save picks from any page with automatic score settlement.',
    icon: Ticket,
    accent: 'text-violet-400 bg-violet-500/15 border-violet-500/30',
  },
]

export function ProWelcomeModal({ open, onOpenChange, isActive, currentPeriodEnd }: Props) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null)

  useEffect(() => {
    if (!open) return
    const canvas = canvasRef.current
    if (!canvas) return
    const ctx = canvas.getContext('2d')
    if (!ctx) return

    const width = (canvas.width = canvas.offsetWidth || 560)
    const height = (canvas.height = canvas.offsetHeight || 420)
    const colors = ['#10b981', '#34d399', '#f59e0b', '#fde047', '#ffffff', '#14b8a6']
    const pieces = Array.from({ length: 72 }, () => ({
      x: width * (0.15 + Math.random() * 0.7),
      y: height * (0.1 + Math.random() * 0.25),
      vx: (Math.random() - 0.5) * 6.5,
      vy: -Math.random() * 5.5 - 1.5,
      size: 4 + Math.random() * 5,
      rot: Math.random() * Math.PI * 2,
      vrot: (Math.random() - 0.5) * 0.22,
      color: colors[Math.floor(Math.random() * colors.length)],
      alpha: 1,
    }))

    let raf = 0
    const start = performance.now()
    const tick = (now: number) => {
      const elapsed = now - start
      ctx.clearRect(0, 0, width, height)
      for (const p of pieces) {
        p.x += p.vx
        p.y += p.vy
        p.vy += 0.16
        p.rot += p.vrot
        if (elapsed > 2600) {
          p.alpha = Math.max(0, 1 - (elapsed - 2600) / 1400)
        }
        ctx.save()
        ctx.globalAlpha = p.alpha
        ctx.translate(p.x, p.y)
        ctx.rotate(p.rot)
        ctx.fillStyle = p.color
        ctx.fillRect(-p.size / 2, -p.size / 3, p.size, p.size * 0.65)
        ctx.restore()
      }
      if (elapsed < 4100) {
        raf = requestAnimationFrame(tick)
      } else {
        ctx.clearRect(0, 0, width, height)
      }
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, [open])

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-xl overflow-hidden border-emerald-500/45 bg-gradient-to-b from-emerald-950/35 via-background to-background p-0 shadow-[0_0_80px_-18px_rgba(16,185,129,0.55)]">
        <canvas
          ref={canvasRef}
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 h-full w-full"
        />

        <div className="relative z-10 space-y-5 p-6">
          <DialogHeader className="items-center text-center space-y-3">
            <div className="relative flex h-20 w-20 items-center justify-center rounded-2xl bg-gradient-to-br from-emerald-500/25 via-amber-400/20 to-teal-500/25 ring-2 ring-emerald-400/50 shadow-lg shadow-emerald-500/25">
              <PicklyMark className="h-12 w-12" />
              <span className="absolute -right-2 -top-2 flex h-7 w-7 items-center justify-center rounded-full bg-amber-400 text-slate-950 shadow">
                <Crown className="h-4 w-4" />
              </span>
            </div>

            <div className="space-y-1.5">
              <div className="flex items-center justify-center gap-2">
                <Badge className="gap-1 bg-gradient-to-r from-emerald-500 to-teal-400 text-slate-950 font-bold">
                  <Sparkles className="h-3 w-3" /> PICKLYPRO PASS UNLOCKED
                </Badge>
              </div>
              <DialogTitle className="text-2xl font-extrabold tracking-tight">
                Welcome to PicklyPro Pass!
              </DialogTitle>
              <DialogDescription className="text-sm">
                {isActive ? (
                  <span className="inline-flex items-center gap-1.5 text-emerald-400 font-medium">
                    <CheckCircle2 className="h-4 w-4" />
                    Full Grade A edge, Smart Money &amp; 10-match tables are live
                    {currentPeriodEnd
                      ? ` · renews ${new Date(currentPeriodEnd).toLocaleDateString('en-GB')}`
                      : ''}
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1.5 text-amber-400">
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    Payment confirmed. Finalizing instant access on your account...
                  </span>
                )}
              </DialogDescription>
            </div>
          </DialogHeader>

          <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
            {LAUNCH_CARDS.map((card) => {
              const Icon = card.icon
              return (
                <Link
                  key={card.href}
                  href={card.href}
                  onClick={() => onOpenChange(false)}
                  className="group flex items-start gap-3 rounded-xl border border-border/80 bg-card/80 p-3.5 transition-all hover:border-emerald-500/60 hover:bg-emerald-500/[0.06]"
                >
                  <span className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border ${card.accent}`}>
                    <Icon className="h-4 w-4" />
                  </span>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center justify-between gap-1 font-semibold text-sm">
                      <span className="truncate">{card.title}</span>
                      <ArrowRight className="h-3.5 w-3.5 shrink-0 text-muted-foreground transition-transform group-hover:translate-x-0.5 group-hover:text-emerald-400" />
                    </div>
                    <p className="mt-0.5 text-[11px] leading-snug text-muted-foreground">
                      {card.desc}
                    </p>
                  </div>
                </Link>
              )
            })}
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border/60 pt-3">
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => onOpenChange(false)}
              className="text-xs text-muted-foreground"
            >
              Stay on pricing
            </Button>
            <Button
              asChild
              size="sm"
              className="gap-1.5 bg-gradient-to-r from-emerald-500 to-teal-400 font-bold text-slate-950 hover:from-emerald-400 hover:to-teal-300"
              onClick={() => onOpenChange(false)}
            >
              <Link href="/top">
                Go to Grade A Top Picks
                <ArrowRight className="h-4 w-4" />
              </Link>
            </Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  )
}
