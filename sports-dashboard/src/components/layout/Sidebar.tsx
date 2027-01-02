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
import { useLang } from '@/store/languageStore'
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
  const { isPl } = useLang()

  return (
    <div className="flex h-full flex-col">
      {/* Grouped navigation links */}
      <nav className="flex-1 overflow-y-auto px-2.5 py-3 space-y-5 scrollbar-thin">
        {NAV_GROUPS.map((group) => (
          <div key={group.title} className="space-y-1">
            {!collapsed && (
              <p className="px-2.5 pb-1 text-[10px] font-semibold uppercase tracking-wider text-muted-foreground/70">
                {isPl && group.titlePl ? group.titlePl : group.title}
              </p>
            )}
            {group.items.map(({ href, label, labelPl, icon: Icon, badge, liveDot }) => {
              const displayLabel = isPl && labelPl ? labelPl : label
              const active = href === '/' ? pathname === '/' : pathname === href || pathname.startsWith(`${href}/`)
              return (
                <Link
                  key={href}
                  href={href}
                  onClick={onNavigate}
                  title={collapsed ? displayLabel : undefined}
                  className={cn(
                    'group relative flex items-center gap-2.5 rounded-md border px-2.5 py-2 text-[13px] font-medium transition-colors',
                    collapsed && 'justify-center px-0',
                    active
                      ? 'border-cobalt-solid/45 bg-cobalt-tint font-semibold text-on-cobalt-tint'
                      : 'border-transparent text-muted-foreground hover:bg-panel-hover hover:text-foreground',
                  )}
                >
                  <Icon
                    className={cn(
                      'h-4 w-4 shrink-0',
                      active ? 'text-on-cobalt-tint' : 'text-muted-foreground group-hover:text-foreground',
                    )}
                  />
                  {!collapsed && (
                    <>
                      <span className="min-w-0 flex-1 truncate">{displayLabel}</span>
                      {liveDot && (
                        <span
                          className={cn(
                            'h-1.5 w-1.5 shrink-0 animate-pulse rounded-full',
                            href === '/live' ? 'bg-live-solid' : 'bg-ev-solid',
                          )}
                          aria-label="Live updates"
                        />
                      )}
                      {badge && (
                        <span
                          className={cn(
                            'shrink-0 rounded px-1.5 py-0.5 font-mono text-[9px] font-bold tracking-wide',
                            badge === 'VIP' || badge === 'PRO'
                              ? 'border border-gold-solid/60 bg-gold-tint text-on-gold-tint'
                              : badge === 'FREE'
                                ? 'border border-ev-solid/50 bg-ev-tint text-on-ev-tint'
                                : 'border border-cobalt-solid/50 bg-cobalt-tint text-on-cobalt-tint',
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
              'flex h-10 w-full items-center justify-center rounded-md border transition-colors',
              isSubscriber
                ? 'border-gold-solid bg-gold-solid text-white hover:opacity-90'
                : 'border-gold-solid bg-gold-tint text-on-gold-tint hover:bg-gold-solid hover:text-white',
            )}
          >
            <Crown className="h-4 w-4" />
          </Link>
        ) : isSubscriber ? (
          <Link
            href={isVip || isOwner ? '/vip-mcp' : '/pricing'}
            onClick={onNavigate}
            className="flex items-center gap-2.5 rounded-md border border-gold-solid bg-gold-tint/70 px-3 py-2.5 text-xs transition-colors hover:bg-gold-tint"
          >
            <Crown className="h-4 w-4 shrink-0 text-on-gold-tint" />
            <div className="min-w-0 flex-1">
              <p className="font-bold text-on-gold-tint">
                {isOwner ? 'Owner VIP Active' : isVip ? 'PicklyPro VIP Active' : 'PicklyPro Pass Active'}
              </p>
              <p className="truncate text-[11px] text-muted-foreground">
                {isVip || isOwner ? 'Grade A + AI MCP unlocked' : 'Grade A & Smart Money unlocked'}
              </p>
            </div>
          </Link>
        ) : (
          <div className="rounded-lg border border-gold-solid/70 bg-gold-tint/45 p-3 space-y-2">
            <div className="flex items-center gap-1.5 text-xs font-bold text-foreground">
              <Sparkles className="h-3.5 w-3.5 text-on-gold-tint" />
              <span>PicklyPro Pass</span>
              <span className="ml-auto rounded border border-gold-solid/60 bg-gold-tint px-1.5 py-0.5 font-mono text-[9px] font-bold text-on-gold-tint">
                {FESTIVE_HOLIDAY_ENABLED ? 'HOLIDAY -50%' : 'SAVE 50%'}
              </span>
            </div>
            <p className="text-[11px] leading-snug text-muted-foreground">
              {isHolidayPromoActive() ? (
                <>
                  Use code <strong className="font-mono text-on-gold-tint">{HOLIDAY_PROMO.code}</strong> for <strong className="text-foreground">50% off</strong> your first billing period until {HOLIDAY_PROMO.validUntilLabel}.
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
              className="h-8 w-full gap-1.5 bg-gold-solid text-xs font-bold text-white hover:opacity-90"
            >
              <Link href="/pricing" onClick={onNavigate}>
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
        'sticky top-0 z-40 hidden h-screen shrink-0 flex-col border-r border-border bg-surface-lowest transition-[width] duration-200 ease-out md:flex',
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
