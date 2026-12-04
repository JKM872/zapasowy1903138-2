// ============================================================================
// Header – top bar with navigation, auth, and theme toggle
// ============================================================================
'use client'

import { useState, useEffect } from 'react'
import Link from 'next/link'
import { usePathname } from 'next/navigation'
import {
  BarChart3, Ticket, Users, Sun, Moon, Menu, LogIn, LogOut, Crown,
  TrendingDown, Star, CalendarDays, LayoutGrid, Layers, Newspaper,
} from 'lucide-react'
import { useTheme } from 'next-themes'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import { Sheet, SheetContent, SheetHeader, SheetTitle, SheetTrigger } from '@/components/ui/sheet'
import { AuthDialog } from '@/components/auth/AuthDialog'
import { PicklyLogo } from '@/components/shared/PicklyLogo'
import { WatchlistDrawer } from '@/components/shared/WatchlistDrawer'
import { useAuthStore } from '@/store/authStore'
import { useSubscription } from '@/hooks/useSubscription'

// Standings are deliberately absent. They need Football-Data.org, and our own
// data cannot stand in: of 72 119 scraped football rows only 21 carry a league
// name, and tennis and basketball carry none. The route still exists, but
// linking to it would send every visitor to an error.
const NAV_ITEMS = [
  { href: '/top',            label: 'Top Picks',      icon: Star         },
  { href: '/totals',         label: 'Lines & Totals', icon: Layers       },
  { href: '/analysis',       label: 'Analysis',       icon: Newspaper    },
  { href: '/fan-favourites', label: 'Fan Favourites', icon: Users        },
  { href: '/weekend',        label: 'Weekend',        icon: CalendarDays },
  { href: '/dropping-odds',  label: 'Dropping Odds',  icon: TrendingDown },
  { href: '/stats',          label: 'Stats',          icon: BarChart3    },
  { href: '/my-bets',        label: 'My Picks',       icon: Ticket       },
]

function NavLinks({ mobile, onNavigate }: { mobile?: boolean; onNavigate?: () => void }) {
  const pathname = usePathname()
  const items = mobile
    ? [{ href: '/', label: 'Matches', icon: LayoutGrid }, ...NAV_ITEMS]
    : NAV_ITEMS

  return (
    <>
      {items.map(({ href, label, icon: Icon }) => {
        const active = pathname === href
        return (
          <Link
            key={href}
            href={href}
            onClick={onNavigate}
            title={label}
            className={cn(
              'flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-md px-2 py-1.5 text-[13px] font-medium transition-colors xl:px-2.5',
              mobile ? 'w-full px-3 py-2.5 text-sm' : '',
              active
                ? 'bg-primary text-primary-foreground shadow-xs'
                : 'text-muted-foreground hover:bg-accent hover:text-accent-foreground',
            )}
          >
            <Icon className="h-4 w-4 shrink-0" />
            {/* Show full text labels on xl+ (1280px+) where all 7 links fit
                comfortably without clipping auth/theme controls; on md–lg show
                crisp icon pills with tooltips. */}
            <span className={mobile ? '' : 'hidden xl:inline'}>{label}</span>
          </Link>
        )
      })}
    </>
  )
}

export function Header() {
  const { theme, setTheme } = useTheme()
  const { user, init, signOut } = useAuthStore()
  const { isSubscriber } = useSubscription()
  const [authOpen, setAuthOpen] = useState(false)
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)

  useEffect(() => { init() }, [init])

  return (
    <header className="sticky top-0 z-50 w-full border-b bg-background/95 backdrop-blur supports-[backdrop-filter]:bg-background/70">
      <div className="mx-auto flex h-14 max-w-[1700px] items-center gap-1.5 px-2 sm:gap-2 sm:px-4">
        {/* Mobile menu */}
        <Sheet open={mobileMenuOpen} onOpenChange={setMobileMenuOpen}>
          <SheetTrigger asChild>
            <Button variant="ghost" size="icon" className="md:hidden">
              <Menu className="h-5 w-5" />
              <span className="sr-only">Menu</span>
            </Button>
          </SheetTrigger>
          <SheetContent side="left" className="w-64">
            <SheetHeader className="pb-2">
              <SheetTitle className="flex items-center text-left">
                <PicklyLogo />
              </SheetTitle>
            </SheetHeader>
            <nav className="mt-2 flex flex-col gap-1">
              <NavLinks mobile onNavigate={() => setMobileMenuOpen(false)} />
            </nav>
          </SheetContent>
        </Sheet>

        {/* Logo */}
        <Link href="/" className="flex shrink-0 items-center" aria-label="Pickly — home">
          <PicklyLogo showTagline compactMobile />
        </Link>

        {/* Desktop nav */}
        <nav className="ml-1 hidden items-center gap-0.5 md:flex xl:ml-3">
          <NavLinks />
        </nav>

        {/* Spacer */}
        <div className="min-w-0 flex-1" />

        {/* Live status pulse (dynamic SaaS feel on desktop) */}
        <div
          className="hidden 2xl:flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-1 text-[11px] font-medium text-emerald-500"
          title="Automated pipelines refresh matches, odds & line-ups every 3–6 hours"
        >
          <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-500" />
          Live Feed
        </div>

        {/* Watchlist (saved interesting matches) */}
        <WatchlistDrawer />

        {/* Premium / Upgrade */}
        <Link href="/pricing" className="shrink-0">
          <Button
            variant={isSubscriber ? 'outline' : 'default'}
            size="sm"
            className={cn(
              'shrink-0 gap-1.5 transition-all',
              isSubscriber
                ? 'border-amber-500/40 bg-amber-500/10 text-amber-500 hover:bg-amber-500/20'
                : 'bg-gradient-to-r from-emerald-600 to-teal-500 text-white shadow-xs hover:from-emerald-500 hover:to-teal-400',
            )}
            title={isSubscriber ? 'Pickly Pro active' : 'Unlock Grade A, Smart Money & Full Tables'}
          >
            <Crown className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">{isSubscriber ? 'Pro Active' : 'Go Pro'}</span>
          </Button>
        </Link>

        {/* Auth controls */}
        {user ? (
          <div className="flex items-center gap-2">
            <span className="hidden sm:inline text-xs text-muted-foreground truncate max-w-[120px]">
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

      {/* Auth dialog */}
      <AuthDialog open={authOpen} onOpenChange={setAuthOpen} />
    </header>
  )
}
