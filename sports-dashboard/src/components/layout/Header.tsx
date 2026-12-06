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
import { WatchlistDrawer } from '@/components/shared/WatchlistDrawer'
import { SupportButton } from '@/components/shared/SupportFeedbackDialog'
import { useAuthStore } from '@/store/authStore'
import { ODDS_FORMAT_OPTIONS, useOddsFormat, type OddsFormat } from '@/store/oddsFormatStore'
import { useSubscription } from '@/hooks/useSubscription'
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
  const [authOpen, setAuthOpen] = useState(false)
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)

  useEffect(() => { init() }, [init])

  const pageTitle = getPageTitle(pathname || '/')

  return (
    <header className="sticky top-0 z-30 w-full border-b bg-background/95 backdrop-blur supports-[backdrop-filter]:bg-background/75">
      <div className="flex h-14 items-center gap-2 px-3 sm:px-5">
        {/* Mobile navigation drawer trigger */}
        <Sheet open={mobileMenuOpen} onOpenChange={setMobileMenuOpen}>
          <SheetTrigger asChild>
            <Button variant="ghost" size="icon" className="md:hidden shrink-0">
              <Menu className="h-5 w-5" />
              <span className="sr-only">Open navigation menu</span>
            </Button>
          </SheetTrigger>
          <SheetContent side="left" className="w-[264px] p-0 flex flex-col">
            <SheetHeader className="h-14 justify-center border-b px-4">
              <SheetTitle className="flex items-center text-left">
                <PicklyLogo showTagline />
              </SheetTitle>
            </SheetHeader>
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

        {/* Live status pulse */}
        <div
          className="hidden lg:flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-1 text-[11px] font-medium text-emerald-500"
          title="Automated pipelines refresh matches, odds & line-ups every 3-6 hours"
        >
          <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-500" />
          Live Feed
        </div>

        {/* Global odds format selector: DEC (EU) · HK (Asia) · MY (SE Asia) · UK · US */}
        <Select value={oddsFormat} onValueChange={(v) => setOddsFormat(v as OddsFormat)}>
          <SelectTrigger
            size="sm"
            aria-label="Odds format"
            title="Switch odds format: Decimal (EU), Hong Kong (Asia), Malay (SE Asia), Fractional (UK), American (US)"
            className="h-8 w-[84px] shrink-0 gap-1 border-border/80 bg-muted/40 px-2 text-xs font-semibold"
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

        {/* Watchlist (saved interesting matches) */}
        <WatchlistDrawer />

        {/* Support & Feedback */}
        <SupportButton />

        {/* Premium / Upgrade */}
        <Link href="/pricing" className="shrink-0">
          <Button
            variant={isSubscriber ? 'outline' : 'default'}
            size="sm"
            className={cn(
              'shrink-0 gap-1.5 transition-all',
              isSubscriber
                ? 'border-amber-400/60 bg-gradient-to-r from-amber-500/20 via-emerald-500/15 to-amber-500/20 font-semibold text-amber-300 shadow-[0_0_16px_-4px_rgba(245,158,11,0.45)] hover:from-amber-500/30 hover:to-emerald-500/25'
                : 'bg-gradient-to-r from-emerald-600 to-teal-500 text-white shadow-xs hover:from-emerald-500 hover:to-teal-400',
            )}
            title={isSubscriber ? 'PicklyPro Pass active, manage plan' : 'Unlock Grade A, Smart Money & Full Tables'}
          >
            <Crown className="h-3.5 w-3.5 text-amber-400" />
            <span className="hidden sm:inline">{isSubscriber ? 'Pro Pass' : 'Go Pro'}</span>
          </Button>
        </Link>

        {/* Auth controls */}
        {user ? (
          <div className="flex items-center gap-1.5">
            <span className="hidden sm:inline text-xs text-muted-foreground truncate max-w-[140px]">
              {user.email}
            </span>
            <Button variant="ghost" size="icon" onClick={() => signOut()} title="Sign out">
              <LogOut className="h-4 w-4" />
            </Button>
          </div>
        ) : (
          <Button variant="outline" size="sm" onClick={() => setAuthOpen(true)} className="shrink-0 gap-1.5">
            <LogIn className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">Sign in</span>
          </Button>
        )}

        {/* Theme toggle */}
        <Button
          variant="ghost"
          size="icon"
          className="shrink-0"
          onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
        >
          <Sun className="h-4 w-4 rotate-0 scale-100 transition-all dark:-rotate-90 dark:scale-0" />
          <Moon className="absolute h-4 w-4 rotate-90 scale-0 transition-all dark:rotate-0 dark:scale-100" />
          <span className="sr-only">Toggle theme</span>
        </Button>
      </div>

      <AuthDialog open={authOpen} onOpenChange={setAuthOpen} />
    </header>
  )
}
