// ============================================================================
// CompactFilters – FlashScore-style top filter bar
// ============================================================================
'use client'

import { useState } from 'react'
import {
  Search,
  SlidersHorizontal,
  Sparkles,
  Zap,
  Target,
  ArrowUpDown,
  X,
  CircleDollarSign,
} from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { Input } from '@/components/ui/input'
import { Sheet, SheetContent, SheetTrigger, SheetHeader, SheetTitle } from '@/components/ui/sheet'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { cn } from '@/lib/utils'
import { useFilterStore } from '@/store/filterStore'
import { FilterBar } from './FilterBar'

const QUICK_CHIPS = [
  {
    id: 'with-odds',
    label: 'With odds',
    icon: CircleDollarSign,
    activeColor: 'bg-primary/15 text-primary border-primary/40',
    filter: { hasOdds: true, hasPredictions: false },
    clear: { hasOdds: false },
    check: (f: ReturnType<typeof useFilterStore.getState>) =>
      f.hasOdds && !f.hasPredictions,
  },
  {
    id: 'ai-picks',
    label: 'Model picks',
    icon: Sparkles,
    activeColor: 'bg-amber-500/15 text-amber-700 dark:text-amber-400 border-amber-300/50',
    filter: { geminiRecommendation: 'HIGH' as const, hasPredictions: true },
    clear: { geminiRecommendation: 'all' as const, hasPredictions: false },
    check: (f: ReturnType<typeof useFilterStore.getState>) =>
      f.geminiRecommendation === 'HIGH',
  },
  {
    id: 'value-bets',
    label: 'Value',
    icon: Zap,
    activeColor: 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-400 border-emerald-300/50',
    filter: { hasOdds: true, hasPredictions: true },
    clear: { hasOdds: false, hasPredictions: false },
    check: (f: ReturnType<typeof useFilterStore.getState>) =>
      f.hasOdds && f.hasPredictions,
  },
  {
    id: 'high-conf',
    label: 'High confidence',
    icon: Target,
    activeColor: 'bg-blue-500/15 text-blue-700 dark:text-blue-400 border-blue-300/50',
    filter: { minConfidence: 70, hasPredictions: true },
    clear: { minConfidence: 0, hasPredictions: false },
    check: (f: ReturnType<typeof useFilterStore.getState>) =>
      f.minConfidence >= 70,
  },
]

const SORT_OPTIONS = [
  { label: 'Time', value: 'time' as const },
  { label: 'Confidence', value: 'confidence' as const },
  { label: 'Sport', value: 'sport' as const },
]

export function CompactFilters({ matchCount }: { matchCount?: number }) {
  const filters = useFilterStore()
  const [sheetOpen, setSheetOpen] = useState(false)

  const toggleChip = (chip: typeof QUICK_CHIPS[number]) => {
    const isActive = chip.check(filters)
    if (isActive) {
      // Clear only the fields owned by this chip, preserving sport/date/search.
      filters.applyQuickFilter(chip.clear)
    } else {
      filters.applyQuickFilter(chip.filter)
    }
  }

  return (
    <div className="flex flex-col gap-1.5 py-0.5 sm:flex-row sm:items-center sm:gap-2">
      {/* Row 1 on mobile (left side on desktop): Search + mobile Sort/Filters */}
      <div className="flex items-center gap-1.5 sm:contents">
        {/* Search */}
        <div className="relative min-w-0 flex-1 sm:w-[220px] sm:flex-none">
          <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-muted-foreground" />
          <Input
            placeholder="Search teams, leagues..."
            value={filters.search}
            onChange={(e) => filters.setSearch(e.target.value)}
            className="h-8 pl-8 pr-8 text-xs"
          />
          {filters.search && (
            <button
              onClick={() => filters.setSearch('')}
              aria-label="Clear search"
              className="absolute right-2 top-1/2 -translate-y-1/2"
            >
              <X className="h-3.5 w-3.5 text-muted-foreground hover:text-foreground" />
            </button>
          )}
        </div>

        {/* Sort & Filters stay visible on mobile row 1 instead of clipping off-screen */}
        <div className="flex shrink-0 items-center gap-0.5 sm:order-last">
          {/* Sort dropdown */}
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button variant="ghost" size="sm" className="h-8 gap-1 px-2 text-xs shrink-0" aria-label="Sort matches">
                <ArrowUpDown className="h-3.5 w-3.5" />
                <span className="hidden sm:inline">
                  {SORT_OPTIONS.find(o => o.value === filters.sortBy)?.label ?? 'Sort'}
                </span>
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end">
              {SORT_OPTIONS.map((opt) => (
                <DropdownMenuItem
                  key={opt.value}
                  onClick={() => {
                    if (filters.sortBy === opt.value) filters.toggleSortOrder()
                    else filters.setSortBy(opt.value)
                  }}
                  className={cn('justify-between gap-2', filters.sortBy === opt.value && 'font-bold')}
                >
                  <span>{opt.label}</span>
                  {filters.sortBy === opt.value && (
                    <span className="text-[10px] text-muted-foreground uppercase">
                      {filters.sortOrder}
                    </span>
                  )}
                </DropdownMenuItem>
              ))}
            </DropdownMenuContent>
          </DropdownMenu>

          {/* More filters (opens sheet with full FilterBar) */}
          <Sheet open={sheetOpen} onOpenChange={setSheetOpen}>
            <SheetTrigger asChild>
              <Button variant="ghost" size="sm" className="relative h-8 gap-1 px-2 text-xs shrink-0" aria-label="All filters">
                <SlidersHorizontal className="h-3.5 w-3.5" />
                <span className="hidden sm:inline">Filters</span>
                {filters.activeFilterCount > 0 && (
                  <Badge className="absolute -top-0.5 -right-0.5 flex h-4 w-4 items-center justify-center p-0 text-[9px] bg-primary text-primary-foreground">
                    {filters.activeFilterCount}
                  </Badge>
                )}
              </Button>
            </SheetTrigger>
            <SheetContent side="right" className="w-[330px] sm:w-[400px] overflow-y-auto px-4">
              <SheetHeader className="pb-2">
                <SheetTitle>Filters</SheetTitle>
              </SheetHeader>
              <div className="mt-2">
                <FilterBar
                  embedded
                  onClose={() => setSheetOpen(false)}
                  matchCount={matchCount}
                />
              </div>
            </SheetContent>
          </Sheet>

          {/* Reset filters */}
          {filters.activeFilterCount > 0 && (
            <Button
              variant="ghost"
              size="sm"
              onClick={filters.resetFilters}
              className="h-8 gap-1 px-2 text-xs text-muted-foreground shrink-0"
            >
              <X className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Clear</span>
            </Button>
          )}
        </div>
      </div>

      {/* Divider (desktop) */}
      <div className="hidden h-5 w-px shrink-0 bg-border sm:block" />

      {/* Row 2 on mobile (middle on desktop): Quick filter chips with zero visible scrollbar */}
      <div className="flex min-w-0 flex-1 items-center gap-1.5 overflow-x-auto scrollbar-none">
        {QUICK_CHIPS.map((chip) => {
          const isActive = chip.check(filters)
          const Icon = chip.icon
          return (
            <Button
              key={chip.id}
              variant="outline"
              size="sm"
              onClick={() => toggleChip(chip)}
              className={cn(
                'h-7 shrink-0 gap-1 rounded-full px-2.5 text-xs',
                isActive && chip.activeColor,
              )}
            >
              <Icon className="h-3 w-3" />
              {chip.label}
            </Button>
          )
        })}
      </div>
    </div>
  )
}
