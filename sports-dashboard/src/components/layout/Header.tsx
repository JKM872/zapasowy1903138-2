// ============================================================================
// Header – clean top utility bar paired with the persistent left Sidebar
// ============================================================================
'use client'

import { useState, useEffect } from 'react'
import Link from 'next/link'
import { usePathname } from 'next/navigation'
import {
  Sun, Moon, Menu, LogIn, LogOut, Crown, PanelLeft, Globe,
} from 'lucide-react'
import { useTheme } from 'next-themes'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import { Sheet, SheetContent, SheetHeader, SheetTitle, SheetTrigger } from '@/components/ui/sheet'
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from '@/components/ui/select'
import { AuthDialog } from '@/components/auth/AuthDialog'
import { PicklyLogo } from '@/components/shared/PicklyLogo'
import { FestiveSnowToggleButton } from '@/components/shared/FestiveOverlay'
import { WatchlistDrawer } from '@/components/shared/WatchlistDrawer'
import { FESTIVE_HOLIDAY_ENABLED } from '@/lib/festive'
import { SupportButton } from '@/components/shared/SupportFeedbackDialog'
import { useAuthStore } from '@/store/authStore'
import { ODDS_FORMAT_OPTIONS, useOddsFormat, type OddsFormat } from '@/store/oddsFormatStore'
import { useLang } from '@/store/languageStore'
import { useSubscription } from '@/hooks/useSubscription'
import { useLiveScores } from '@/hooks/useMatches'
import { SidebarNavContent } from './Sidebar'
import { getPageTitle } from './navConfig'

export function Header({
  collapsed = false,
  onToggleSidebar,
}: {
  collapsed?: boolean
  onToggleSidebar?: () => void
}) {
  const pathname = usePathname()
  const { theme, setTheme } = useTheme()
  const { user, init, signOut } = useAuthStore()
  const { isSubscriber } = useSubscription()
  const { format: oddsFormat, setFormat: setOddsFormat } = useOddsFormat()
  const { lang, toggleLang, t } = useLang()
  const [authOpen, setAuthOpen] = useState(false)
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)
  const { data: liveScores = [] } = useLiveScores('all')
  const liveCount = Array.isArray(liveScores)
    ? liveScores.filter((s) => s?.status === 'live' || s?.status === 'halftime').length
    : 0
  const isOnLive = pathname === '/live'

  useEffect(() => { init() }, [init])

  const pageTitle = getPageTitle(pathname || '/')

  return (
    <header className="sticky top-0 z-30 w-full border-b border-border bg-surface-lowest">
      <div className="flex h-14 items-center gap-1 px-2 sm:gap-2 sm:px-5">
        {/* Mobile navigation drawer trigger */}
        <Sheet open={mobileMenuOpen} onOpenChange={setMobileMenuOpen}>
          <SheetTrigger asChild>
            <Button variant="ghost" size="icon" className="h-8 w-8 md:hidden shrink-0">
              <Menu className="h-5 w-5" />
              <span className="sr-only">Open navigation menu</span>
            </Button>
          </SheetTrigger>
          <SheetContent side="left" className="w-[272px] p-0 flex flex-col">
            <SheetHeader className="h-14 justify-center border-b px-4">
              <SheetTitle className="flex items-center text-left">
                <PicklyLogo showTagline />
              </SheetTitle>
            </SheetHeader>
            {/* Mobile quick settings: Odds format, Support, Theme */}
            <div className="flex items-center justify-between gap-2 border-b bg-muted/30 px-3 py-2 sm:hidden">
              <Select value={oddsFormat} onValueChange={(v) => setOddsFormat(v as OddsFormat)}>
                <SelectTrigger
                  size="sm"
                  aria-label="Odds format"
                  className={cn(
                    'h-8 w-[90px] shrink-0 gap-1 border-border/80 bg-background px-2 text-xs font-semibold',
                    oddsFormat !== 'dec' && 'border-amber-500/60 bg-amber-500/15 text-amber-400',
                  )}
                >
                  <Globe className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
                  <SelectValue placeholder="DEC">{oddsFormat.toUpperCase()}</SelectValue>
                </SelectTrigger>
                <SelectContent align="start" className="min-w-[230px]">
                  {ODDS_FORMAT_OPTIONS.map((opt) => (
                    <SelectItem key={opt.id} value={opt.id} textValue={opt.short}>
                      <div className="flex w-full items-center justify-between gap-3 text-xs">
                        <span className="flex items-center gap-2">
                          <span className="inline-block w-7 font-mono font-bold text-primary">
                            {opt.short}
                          </span>
                          <span className="text-foreground">{opt.label}</span>
                        </span>
                        <span className="font-mono text-[11px] text-muted-foreground">
                          {opt.example}
                        </span>
                      </div>
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <div className="flex items-center gap-1">
                <WatchlistDrawer />
                <FestiveSnowToggleButton />
                <SupportButton />
                <Button
                  variant="ghost"
                  size="icon"
                  className="h-8 w-8 shrink-0"
                  onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
                >
                  <Sun className="h-4 w-4 rotate-0 scale-100 transition-all dark:-rotate-90 dark:scale-0" />
                  <Moon className="absolute h-4 w-4 rotate-90 scale-0 transition-all dark:rotate-0 dark:scale-100" />
                  <span className="sr-only">Toggle theme</span>
                </Button>
              </div>
            </div>
            <div className="min-h-0 flex-1">
              <SidebarNavContent onNavigate={() => setMobileMenuOpen(false)} />
            </div>
          </SheetContent>
        </Sheet>

        {/* Mobile logo (desktop logo lives in the left Sidebar) */}
        <Link href="/" className="flex shrink-0 items-center md:hidden" aria-label="PicklyPro home">
          <PicklyLogo compactMobile />
        </Link>

        {/* Desktop sidebar quick-toggle + clean current-section indicator */}
        <div className="hidden md:flex items-center gap-2.5 min-w-0">
          {onToggleSidebar && (
            <Button
              variant="ghost"
              size="icon"
              onClick={onToggleSidebar}
              className="h-8 w-8 shrink-0 text-muted-foreground hover:text-foreground"
              title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
              aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            >
              <PanelLeft className="h-4 w-4" />
            </Button>
          )}
          <span className="truncate text-sm font-semibold tracking-tight text-foreground/90">
            {pageTitle}
          </span>
        </div>

        {/* Spacer */}
        <div className="min-w-0 flex-1" />

        {/* Prominent LIVE button — compact on 390px mobile so Sign in never clips offscreen */}
        <Link
          href="/live"
          translate="no"
          aria-label={liveCount > 0 ? `Live matches (${liveCount} ongoing)` : 'Live matches'}
          title={t('Otwórz centrum meczów NA ŻYWO (wyniki, statystyki, składy)', 'Open Live Match Centre (live scores, shots, stats & lineups)')}
          className={cn(
            'notranslate inline-flex h-8 shrink-0 items-center gap-1 whitespace-nowrap rounded-md border px-1.5 text-[11px] font-bold transition-colors sm:gap-1.5 sm:px-2.5 sm:text-xs',
            isOnLive
              ? 'border-red-700 bg-red-700 text-white'
              : 'border-live-solid bg-live-solid text-white hover:bg-red-700',
          )}
        >
          <span className="h-1.5 w-1.5 shrink-0 animate-pulse rounded-full bg-white" />
          <span>LIVE</span>
          {liveCount > 0 && (
            <span className="rounded bg-black/25 px-1 py-0 font-mono text-[10px] font-bold tabular-nums text-white sm:px-1.5">
              {liveCount}
            </span>
          )}
        </Link>

        {/* 1-click PL / EN language switcher */}
        <button
          type="button"
          translate="no"
          onClick={toggleLang}
          aria-label={t('Zmień język na angielski', 'Switch language to Polish')}
          title={t('Przełącz język aplikacji i artykułów AI (PL / EN)', 'Switch app & AI articles language (PL / EN)')}
          className="notranslate inline-flex h-8 shrink-0 items-center rounded-md border border-border bg-panel px-1.5 font-mono text-[10px] font-bold text-foreground transition-colors hover:bg-panel-hover sm:px-2 sm:text-[11px]"
        >
          <span className={lang === 'pl' ? 'text-primary' : 'text-muted-foreground'}>PL</span>
          <span className="mx-0.5 text-muted-foreground/50">/</span>
          <span className={lang === 'en' ? 'text-primary' : 'text-muted-foreground'}>EN</span>
        </button>

        {/* Global odds format selector: DEC (EU) · HK (Asia) · MY (SE Asia) · UK · US (desktop/tablet) */}
        <div className="hidden sm:inline-flex notranslate" translate="no">
          <Select value={oddsFormat} onValueChange={(v) => setOddsFormat(v as OddsFormat)}>
            <SelectTrigger
              size="sm"
              aria-label="Odds format"
              title="Switch odds format: Decimal (EU), Hong Kong (Asia), Malay (SE Asia), Fractional (UK), American (US)"
              className={cn(
                'h-8 w-[84px] shrink-0 gap-1 border-border/80 bg-muted/40 px-2 text-xs font-semibold',
                oddsFormat !== 'dec' && 'border-amber-500/60 bg-amber-500/15 text-amber-400',
              )}
            >
              <Globe className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
              <SelectValue placeholder="DEC">{oddsFormat.toUpperCase()}</SelectValue>
            </SelectTrigger>
            <SelectContent align="end" className="min-w-[235px]">
              {ODDS_FORMAT_OPTIONS.map((opt) => (
                <SelectItem key={opt.id} value={opt.id} textValue={opt.short}>
                  <div className="flex w-full items-center justify-between gap-3 text-xs">
                    <span className="flex items-center gap-2">
                      <span className="inline-block w-7 font-mono font-bold text-primary">
                        {opt.short}
                      </span>
                      <span className="text-foreground">{opt.label}</span>
                    </span>
                    <span className="font-mono text-[11px] text-muted-foreground">
                      {opt.example}
                    </span>
                  </div>
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>

        {/* Watchlist (desktop/tablet; on mobile inside nav drawer so Sign in stays visible at 390px) */}
        <div className="hidden sm:inline-flex">
          <WatchlistDrawer />
        </div>

        {/* Support & Feedback (desktop/tablet; on mobile inside navigation drawer) */}
        <div className="hidden sm:inline-flex">
          <SupportButton />
        </div>

        {/* Premium / Upgrade — Stitch Gold Pass */}
        <Link href="/pricing" className="shrink-0">
          <Button
            variant="outline"
            size="sm"
            className={cn(
              'h-8 w-8 shrink-0 gap-1 px-0 text-xs font-bold transition-colors sm:w-auto sm:gap-1.5 sm:px-3',
              isSubscriber
                ? 'border-gold-solid bg-gold-solid text-white hover:opacity-90'
                : 'border-gold-solid bg-gold-tint text-on-gold-tint hover:bg-gold-solid hover:text-white',
            )}
            title={isSubscriber ? t('PicklyPro Pass aktywny', 'PicklyPro Pass active, manage plan') : t('Odblokuj Grade A i Smart Money', 'Unlock Grade A, Smart Money & Full Tables')}
          >
            <Crown className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">{isSubscriber ? 'Pro Pass' : 'PicklyPro Pass'}</span>
          </Button>
        </Link>

        {/* Auth controls — always comfortably inside 390px mobile */}
        {user ? (
          <div className="flex items-center gap-1 shrink-0">
            <span className="hidden md:inline text-xs text-muted-foreground truncate max-w-[140px]">
              {user.email}
            </span>
            <Button variant="ghost" size="icon" className="h-8 w-8 shrink-0" onClick={() => signOut()} title={t('Wyloguj', 'Sign out')}>
              <LogOut className="h-4 w-4" />
            </Button>
          </div>
        ) : (
          <Button variant="outline" size="sm" onClick={() => setAuthOpen(true)} className="h-8 w-8 shrink-0 gap-1.5 px-0 sm:w-auto sm:px-3" aria-label={t('Zaloguj się', 'Sign in')}>
            <LogIn className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">{t('Zaloguj', 'Sign in')}</span>
          </Button>
        )}

        {/* Festive snow pause/play toggle (desktop/tablet) */}
        <FestiveSnowToggleButton className="hidden sm:inline-flex" />

        {/* Theme toggle (desktop/tablet; on mobile inside navigation drawer) */}
        <Button
          variant="ghost"
          size="icon"
          className="hidden h-8 w-8 shrink-0 sm:inline-flex"
          onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
        >
          <Sun className="h-4 w-4 rotate-0 scale-100 transition-all dark:-rotate-90 dark:scale-0" />
          <Moon className="absolute h-4 w-4 rotate-90 scale-0 transition-all dark:rotate-0 dark:scale-100" />
          <span className="sr-only">Toggle theme</span>
        </Button>
      </div>

      {/* Subtle holiday shimmer hairline + micro-lights along header seam */}
      {FESTIVE_HOLIDAY_ENABLED && (
        <div aria-hidden="true" className="pointer-events-none relative h-[2px] w-full festive-garland-line">
          <div className="mx-auto flex max-w-[1700px] items-center justify-between px-6 sm:px-14">
            {[
              { cls: 'bg-amber-300 shadow-[0_0_8px_rgba(251,191,36,0.9)]', delay: '0s' },
              { cls: 'bg-emerald-400 shadow-[0_0_8px_rgba(52,211,153,0.9)]', delay: '0.6s' },
              { cls: 'bg-rose-400 shadow-[0_0_8px_rgba(251,113,133,0.9)]', delay: '1.2s' },
              { cls: 'bg-sky-200 shadow-[0_0_8px_rgba(186,230,253,0.9)]', delay: '1.8s' },
              { cls: 'bg-amber-300 shadow-[0_0_8px_rgba(251,191,36,0.9)]', delay: '2.4s' },
              { cls: 'bg-emerald-400 shadow-[0_0_8px_rgba(52,211,153,0.9)]', delay: '0.9s' },
              { cls: 'bg-rose-400 shadow-[0_0_8px_rgba(251,113,133,0.9)]', delay: '1.5s' },
              { cls: 'bg-amber-300 shadow-[0_0_8px_rgba(251,191,36,0.9)]', delay: '2.1s' },
            ].map((b, idx) => (
              <span
                key={idx}
                className={cn('festive-bulb -mt-[1px] h-[4px] w-[4px] rounded-full', b.cls)}
                style={{ animationDelay: b.delay }}
              />
            ))}
          </div>
        </div>
      )}

      <AuthDialog open={authOpen} onOpenChange={setAuthOpen} />
    </header>
  )
}
