// ============================================================================
// Sidebar – sleek collapsible left navigation rail for desktop & mobile drawer
// ============================================================================
'use client'

import Link from 'next/link'
import { usePathname } from 'next/navigation'
import { Crown, PanelLeftClose, PanelLeftOpen, Sparkles } from 'lucide-react'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import { PicklyLogo, PicklyMark } from '@/components/shared/PicklyLogo'
import { useSubscription } from '@/hooks/useSubscription'
import { FESTIVE_HOLIDAY_ENABLED, HOLIDAY_PROMO, isHolidayPromoActive } from '@/lib/festive'
import { NAV_GROUPS } from './navConfig'

export function SidebarNavContent({
  collapsed = false,
  onNavigate,
}: {
  collapsed?: boolean
  onNavigate?: () => void
}) {
  const pathname = usePathname()
  const { isSubscriber, isVip, isOwner } = useSubscription()

  return (
    <div className="flex h-full flex-col">
      {/* Grouped navigation links */}
      <nav className="flex-1 overflow-y-auto px-2.5 py-3 space-y-5 scrollbar-thin">
        {NAV_GROUPS.map((group) => (
          <div key={group.title} className="space-y-1">
            {!collapsed && (
              <p className="px-2.5 pb-1 text-[10px] font-semibold uppercase tracking-wider text-muted-foreground/70">
                {group.title}
              </p>
            )}
            {group.items.map(({ href, label, icon: Icon, badge, liveDot }) => {
              const active = href === '/' ? pathname === '/' : pathname === href || pathname.startsWith(`${href}/`)
              return (
                <Link
                  key={href}
                  href={href}
                  onClick={onNavigate}
                  title={collapsed ? label : undefined}
                  className={cn(
                    'group relative flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-[13px] font-medium transition-all',
                    collapsed && 'justify-center px-0',
                    active
                      ? 'bg-primary text-primary-foreground shadow-xs'
                      : 'text-muted-foreground hover:bg-accent hover:text-accent-foreground',
                  )}
                >
                  <Icon
                    className={cn(
                      'h-4 w-4 shrink-0 transition-transform group-hover:scale-105',
                      active ? 'text-primary-foreground' : 'text-muted-foreground group-hover:text-foreground',
                    )}
                  />
                  {!collapsed && (
                    <>
                      <span className="min-w-0 flex-1 truncate">{label}</span>
                      {liveDot && (
                        <span
                          className={cn(
                            'h-1.5 w-1.5 shrink-0 animate-pulse rounded-full',
                            active ? 'bg-primary-foreground' : (href === '/live' ? 'bg-red-500' : 'bg-emerald-500'),
                          )}
                          aria-label="Live updates"
                        />
                      )}
                      {badge && (
                        <span
                          className={cn(
                            'shrink-0 rounded px-1.5 py-0.5 text-[9px] font-bold tracking-wide',
                            active
                              ? 'bg-black/20 text-primary-foreground'
                              : badge === 'VIP'
                                ? 'bg-amber-400/15 text-amber-400 ring-1 ring-inset ring-amber-400/30'
                                : badge === 'PRO'
                                  ? 'bg-amber-500/15 text-amber-500'
                                  : 'bg-emerald-500/15 text-emerald-500',
                          )}
                        >
                          {badge}
                        </span>
                      )}
                    </>
                  )}
                  {collapsed && liveDot && (
                    <span className={cn('absolute right-2 top-2 h-1.5 w-1.5 rounded-full', href === '/live' ? 'bg-red-500' : 'bg-emerald-500')} />
                  )}
                </Link>
              )
            })}
          </div>
        ))}
      </nav>

      {/* Bottom Pro Card / Active Pill */}
      <div className="border-t p-2.5">
        {collapsed ? (
          <Link
            href="/pricing"
            onClick={onNavigate}
            title={isSubscriber ? 'PicklyPro Pass Active' : 'Upgrade to PicklyPro Pass'}
            className={cn(
              'flex h-10 w-full items-center justify-center rounded-lg transition-colors',
              isSubscriber
                ? 'border border-amber-500/35 bg-amber-500/10 text-amber-500 hover:bg-amber-500/20'
                : 'bg-gradient-to-br from-emerald-600 to-teal-500 text-white hover:from-emerald-500 hover:to-teal-400',
            )}
          >
            <Crown className="h-4 w-4" />
          </Link>
        ) : isSubscriber ? (
          <Link
            href={isVip || isOwner ? '/vip-mcp' : '/pricing'}
            onClick={onNavigate}
            className={cn(
              'flex items-center gap-2.5 rounded-lg border px-3 py-2.5 text-xs transition-colors',
              isVip || isOwner
                ? 'border-amber-400/45 bg-gradient-to-r from-amber-500/15 via-amber-500/5 to-emerald-500/10 hover:border-amber-400/65'
                : 'border-amber-500/35 bg-amber-500/10 hover:bg-amber-500/15',
            )}
          >
            <Crown className={cn('h-4 w-4 shrink-0', isVip || isOwner ? 'text-amber-400' : 'text-amber-500')} />
            <div className="min-w-0 flex-1">
              <p className={cn('font-semibold', isVip || isOwner ? 'text-amber-300' : 'text-amber-500')}>
                {isOwner ? 'Owner VIP Active' : isVip ? 'PicklyPro VIP Active' : 'PicklyPro Pass Active'}
              </p>
              <p className="truncate text-[11px] text-muted-foreground">
                {isVip || isOwner ? 'Grade A + AI MCP unlocked' : 'Grade A & Smart Money unlocked'}
              </p>
            </div>
          </Link>
        ) : (
          <div
            className={cn(
              'relative overflow-hidden rounded-xl border p-3 space-y-2',
              FESTIVE_HOLIDAY_ENABLED
                ? 'border-amber-400/40 bg-gradient-to-br from-emerald-500/[0.15] via-card to-amber-500/[0.10] shadow-[0_0_24px_-10px_rgba(251,191,36,0.45)]'
                : 'border-emerald-500/35 bg-gradient-to-br from-emerald-500/[0.14] via-card to-teal-500/[0.06] shadow-[0_0_24px_-10px_rgba(16,185,129,0.45)]',
            )}
          >
            <div className="flex items-center gap-1.5 text-xs font-bold text-foreground">
              <Sparkles className={cn('h-3.5 w-3.5', FESTIVE_HOLIDAY_ENABLED ? 'text-amber-400' : 'text-emerald-400')} />
              <span>PicklyPro Pass</span>
              <span
                className={cn(
                  'ml-auto rounded-full px-1.5 py-0.5 font-mono text-[9px] font-bold',
                  FESTIVE_HOLIDAY_ENABLED
                    ? 'bg-amber-400/20 text-amber-300'
                    : 'bg-emerald-500/20 text-emerald-400',
                )}
              >
                {FESTIVE_HOLIDAY_ENABLED ? 'HOLIDAY -50%' : 'SAVE 50%'}
              </span>
            </div>
            <p className="text-[11px] leading-snug text-muted-foreground">
              {isHolidayPromoActive() ? (
                <>
                  Use code <strong className="font-mono text-amber-300">{HOLIDAY_PROMO.code}</strong> for <strong className="text-foreground">50% off</strong> your first billing period until {HOLIDAY_PROMO.validUntilLabel}.
                </>
              ) : (
                <>
                  Grade A picks, 10-match O/U tables &amp; Smart Money from <strong className="text-foreground">$3.46/wk</strong>.
                </>
              )}
            </p>
            <Button
              asChild
              size="sm"
              className="h-8 w-full gap-1.5 bg-gradient-to-r from-emerald-500 to-teal-400 text-xs font-bold text-slate-950 shadow-sm shadow-emerald-500/25 hover:from-emerald-400 hover:to-teal-300"
            >
              <Link href={isHolidayPromoActive() ? `/pricing?promo=${HOLIDAY_PROMO.code}` : '/pricing'} onClick={onNavigate}>
                <Crown className="h-3.5 w-3.5" /> {isHolidayPromoActive() ? 'Claim Holiday -50%' : 'Unlock Pro'}
              </Link>
            </Button>
          </div>
        )}
      </div>
    </div>
  )
}

export function Sidebar({
  collapsed,
  onToggle,
}: {
  collapsed: boolean
  onToggle: () => void
}) {
  return (
    <aside
      aria-label="Primary navigation"
      className={cn(
        'sticky top-0 z-40 hidden h-screen shrink-0 flex-col border-r bg-background/95 backdrop-blur transition-[width] duration-200 ease-out md:flex',
        collapsed ? 'w-[64px]' : 'w-[228px]',
      )}
    >
      {/* Brand + collapse toggle aligned with top header height (h-14) */}
      <div
        className={cn(
          'flex h-14 shrink-0 items-center border-b px-3',
          collapsed ? 'justify-center px-1.5' : 'justify-between',
        )}
      >
        <Link
          href="/"
          aria-label="PicklyPro home"
          className="flex min-w-0 items-center overflow-hidden"
        >
          {collapsed ? (
            <PicklyMark className="h-8 w-8" />
          ) : (
            <PicklyLogo showTagline />
          )}
        </Link>
        {!collapsed && (
          <Button
            variant="ghost"
            size="icon"
            onClick={onToggle}
            className="h-7 w-7 shrink-0 text-muted-foreground hover:text-foreground"
            title="Collapse sidebar"
            aria-label="Collapse sidebar"
          >
            <PanelLeftClose className="h-4 w-4" />
          </Button>
        )}
      </div>

      {/* Expand button cleanly placed at top of rail when collapsed */}
      {collapsed && (
        <div className="flex justify-center border-b py-1.5">
          <Button
            variant="ghost"
            size="icon"
            onClick={onToggle}
            className="h-7 w-7 text-muted-foreground hover:text-foreground"
            title="Expand sidebar"
            aria-label="Expand sidebar"
          >
            <PanelLeftOpen className="h-4 w-4" />
          </Button>
        </div>
      )}

      <div className="min-h-0 flex-1">
        <SidebarNavContent collapsed={collapsed} />
      </div>
    </aside>
  )
}
