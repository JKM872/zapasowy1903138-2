// ============================================================================
// Shared navigation groups for Left Sidebar, Mobile Drawer & Top Header title
// ============================================================================
import {
  BarChart3,
  BookOpen,
  Bot,
  Calculator,
  Crown,
  Layers,
  LayoutGrid,
  Newspaper,
  Radio,
  Star,
  Ticket,
  TrendingDown,
  Trophy,
  Users,
  type LucideIcon,
} from 'lucide-react'

export interface NavItem {
  href: string
  label: string
  labelPl?: string
  pageTitle: string
  icon: LucideIcon
  badge?: string
  liveDot?: boolean
}

export interface NavGroup {
  title: string
  titlePl?: string
  items: NavItem[]
}

export const NAV_GROUPS: NavGroup[] = [
  {
    title: 'Core',
    titlePl: 'Główne',
    items: [
      { href: '/',         label: 'Matches',        labelPl: 'Mecze',          pageTitle: 'Daily Matches & Odds',              icon: LayoutGrid },
      { href: '/live',     label: 'Live',           labelPl: 'Na żywo',        pageTitle: 'Live Match Centre & Momentum',      icon: Radio, liveDot: true },
      { href: '/grade-a',  label: 'Grade A',        labelPl: 'Grade A',        pageTitle: 'Grade A Exclusive & Odds Analysis', icon: Crown, badge: 'PRO' },
      { href: '/top',      label: 'Top Picks',      labelPl: 'Top Typy',       pageTitle: 'Top Picks',                         icon: Star,      badge: 'PRO' },
      { href: '/standings',label: 'Tables',         labelPl: 'Tabele',         pageTitle: 'League & Cup Tables',               icon: Trophy },
      { href: '/totals',   label: 'Lines & Totals', labelPl: 'Linie i Bramki', pageTitle: 'Lines & Totals',                    icon: Layers },
      { href: '/analysis', label: 'Analysis',       labelPl: 'Artykuły AI',    pageTitle: 'Match Analysis & Previews',         icon: Newspaper, badge: 'AI' },
      { href: '/vip-mcp',  label: 'AI MCP',         labelPl: 'AI MCP',         pageTitle: 'VIP AI MCP Connector',              icon: Bot,       badge: 'VIP' },
    ],
  },
  {
    title: 'Markets',
    titlePl: 'Rynki',
    items: [
      { href: '/dropping-odds',  label: 'Dropping Odds',  labelPl: 'Spadki kursów',  pageTitle: 'Dropping Odds & Smart Money', icon: TrendingDown, liveDot: true },
      { href: '/fan-favourites', label: 'Fan Favourites', labelPl: 'Faworyci fanów', pageTitle: 'Fan Favourites',              icon: Users },
    ],
  },
  {
    title: 'Personal',
    titlePl: 'Moje',
    items: [
      { href: '/my-bets',    label: 'My Picks',       labelPl: 'Moje Typy',     pageTitle: 'My Picks & Coupon Tracker', icon: Ticket },
      { href: '/stats',      label: 'Stats',          labelPl: 'Statystyki',    pageTitle: 'Performance & Statistics',  icon: BarChart3 },
      { href: '/tools',      label: 'Calculators',    labelPl: 'Kalkulatory',   pageTitle: 'Free Betting Calculators',  icon: Calculator, badge: 'FREE' },
      { href: '/how-to-use', label: 'How to use',     labelPl: 'Jak używać',    pageTitle: 'How to Use PicklyPro',      icon: BookOpen },
    ],
  },
]

export const ALL_NAV_ITEMS: NavItem[] = NAV_GROUPS.flatMap((g) => g.items)

const EXTRA_TITLES: Record<string, string> = {
  '/pricing': 'PicklyPro Plans',
  '/vip-mcp': 'VIP AI MCP Connector',
  '/vip-mcp/authorize': 'Authorize AI MCP Client',
  '/tools': 'Free Betting Calculators',
  '/compare': 'Compare Analytics Tools',
  '/about': 'About PicklyPro',
  '/contact': 'Contact PicklyPro',
  '/team': 'Team History & Form',
  '/match': 'Match Details & Live Stats',
  '/standings': 'League & Cup Tables',
  '/live': 'Live Match Centre & Momentum',
  '/grade-a': 'Grade A Exclusive & Odds Analysis',
  '/leaderboard': 'Leaderboard',
  '/responsible-gambling': 'Responsible Gambling',
  '/privacy': 'Privacy Policy',
  '/terms': 'Terms of Service',
}

export function getPageTitle(pathname: string): string {
  const exact = ALL_NAV_ITEMS.find((i) => i.href === pathname)
  if (exact) return exact.pageTitle
  if (EXTRA_TITLES[pathname]) return EXTRA_TITLES[pathname]
  const prefix = ALL_NAV_ITEMS.find((i) => i.href !== '/' && pathname.startsWith(i.href))
  return prefix?.pageTitle ?? 'PicklyPro Analytics'
}
