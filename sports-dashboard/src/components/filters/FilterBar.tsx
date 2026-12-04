// ============================================================================
// FilterBar – clean, responsive filtering controls (standalone or inside Sheet)
// ============================================================================
'use client'

import { useState } from 'react'
import { format, isToday, isTomorrow } from 'date-fns'
import {
  Filter, X, CalendarIcon, Search, ArrowUpNarrowWide, ArrowDownWideNarrow,
} from 'lucide-react'
import { Card } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Switch } from '@/components/ui/switch'
import { Slider } from '@/components/ui/slider'
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from '@/components/ui/select'
import {
  Popover, PopoverContent, PopoverTrigger,
} from '@/components/ui/popover'
import { Calendar } from '@/components/ui/calendar'
import { cn } from '@/lib/utils'
import { SPORTS, QUICK_FILTERS, SHOW_FAN_VOTE } from '@/lib/constants'
import { SportIcon } from '@/components/shared/SportIcon'
import { useFilterStore } from '@/store/filterStore'
import type { Sport } from '@/lib/types'

interface FilterBarProps {
  /** True when rendered inside the slide-over Filters Sheet (hides duplicate card header). */
  embedded?: boolean
  /** Optional callback to close the parent drawer when clicking "Apply". */
  onClose?: () => void
  /** Optional filtered count to show live feedback in the footer button. */
  matchCount?: number
}

export function FilterBar({ embedded = false, onClose, matchCount }: FilterBarProps) {
  const store = useFilterStore()
  const [datePopoverOpen, setDatePopoverOpen] = useState(false)

  const isPresetActive = (id: string): boolean => {
    switch (id) {
      case 'top-conf':
        return store.minConfidence >= 70 && store.hasPredictions
      case 'model-picks':
        return store.geminiRecommendation === 'HIGH'
      case 'with-odds':
        return store.hasOdds
      case 'today':
        return store.date != null && isToday(store.date)
      case 'tomorrow':
        return store.date != null && isTomorrow(store.date)
      default:
        return false
    }
  }

  const togglePreset = (qf: (typeof QUICK_FILTERS)[number]) => {
    if (isPresetActive(qf.id)) {
      if (qf.id === 'top-conf') {
        store.applyQuickFilter({ minConfidence: 0, hasPredictions: false })
      } else if (qf.id === 'model-picks') {
        store.applyQuickFilter({ geminiRecommendation: 'all', hasPredictions: false })
      } else if (qf.id === 'with-odds') {
        store.setHasOdds(false)
      } else if (qf.id === 'today' || qf.id === 'tomorrow') {
        store.setDate(null)
      }
      return
    }
    store.applyQuickFilter(qf.action as Parameters<typeof store.applyQuickFilter>[0])
  }

  const content = (
    <div className="space-y-4">
      {/* Header row (no duplicate "Filters" title when embedded inside Sheet) */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          {!embedded && (
            <>
              <Filter className="h-4 w-4 text-muted-foreground" />
              <span className="font-semibold text-sm">Filters</span>
            </>
          )}
          {store.activeFilterCount > 0 ? (
            <Badge variant="secondary" className="text-[11px]">
              {store.activeFilterCount} active
            </Badge>
          ) : (
            embedded && <span className="text-xs text-muted-foreground">No active filters</span>
          )}
        </div>
        <Button
          type="button"
          variant="ghost"
          size="sm"
          className="h-7 text-xs"
          onClick={store.resetFilters}
          disabled={store.activeFilterCount === 0}
        >
          <X className="h-3 w-3 mr-1" /> Clear all
        </Button>
      </div>

      {/* Search */}
      <div className="relative">
        <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
        <Input
          placeholder="Search teams or competition…"
          className="pl-8 pr-8 h-9 text-sm"
          value={store.search}
          onChange={(e) => store.setSearch(e.target.value)}
        />
        {store.search && (
          <button
            type="button"
            onClick={() => store.setSearch('')}
            aria-label="Clear search"
            className="absolute right-2.5 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        )}
      </div>

      {/* Main controls grid — 2 cols inside drawer, 4 cols when standalone */}
      <div className={cn('grid gap-3', embedded ? 'grid-cols-2' : 'grid-cols-2 md:grid-cols-4')}>
        {/* Sport */}
        <div className="space-y-1.5">
          <Label className="text-xs">Sport</Label>
          <Select value={store.sport} onValueChange={(v) => store.setSport(v as Sport | 'all')}>
            <SelectTrigger className="h-9 text-sm">
              <SelectValue placeholder="All sports" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All sports</SelectItem>
              {SPORTS.map((s) => (
                <SelectItem key={s.id} value={s.id}>
                  <span className="flex items-center gap-2">
                    <SportIcon sport={s.id} colored className="h-4 w-4" />
                    {s.name}
                  </span>
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>

        {/* Date */}
        <div className="space-y-1.5">
          <Label className="text-xs">Date</Label>
          <Popover open={datePopoverOpen} onOpenChange={setDatePopoverOpen}>
            <PopoverTrigger asChild>
              <Button type="button" variant="outline" className="w-full h-9 justify-start text-sm font-normal px-2.5">
                <CalendarIcon className="mr-1.5 h-3.5 w-3.5 shrink-0" />
                <span className="truncate">
                  {store.date ? format(store.date, 'dd MMM yyyy') : 'Today'}
                </span>
              </Button>
            </PopoverTrigger>
            <PopoverContent className="w-auto p-0" align="end">
              <Calendar
                mode="single"
                selected={store.date ?? undefined}
                onSelect={(d) => {
                  store.setDate(d ?? null)
                  setDatePopoverOpen(false)
                }}
              />
            </PopoverContent>
          </Popover>
        </div>

        {/* Confidence */}
        <div className="space-y-1.5">
          <Label className="text-xs">Min confidence: {store.minConfidence}%</Label>
          <Slider
            value={[store.minConfidence]}
            onValueChange={([v]) => store.setMinConfidence(v)}
            min={0}
            max={95}
            step={5}
            className="pt-2.5"
          />
        </div>

        {/* Sort */}
        <div className="space-y-1.5">
          <Label className="text-xs">Sort by</Label>
          <div className="flex gap-1">
            <Select
              value={store.sortBy}
              onValueChange={(v) => store.setSortBy(v as 'time' | 'confidence' | 'sport')}
            >
              <SelectTrigger className="h-9 text-sm flex-1">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="time">Time</SelectItem>
                <SelectItem value="confidence">Confidence</SelectItem>
                <SelectItem value="sport">Sport</SelectItem>
              </SelectContent>
            </Select>
            <Button
              type="button"
              variant={store.sortOrder === 'desc' ? 'secondary' : 'outline'}
              size="icon"
              className="h-9 w-9 shrink-0"
              onClick={store.toggleSortOrder}
              title={store.sortOrder === 'asc' ? 'Ascending (click to reverse)' : 'Descending (click to reverse)'}
              aria-label={`Sort order: ${store.sortOrder}`}
            >
              {store.sortOrder === 'asc'
                ? <ArrowUpNarrowWide className="h-4 w-4" />
                : <ArrowDownWideNarrow className="h-4 w-4 text-primary" />}
            </Button>
          </div>
        </div>
      </div>

      {/* Toggles */}
      <div className="flex flex-wrap gap-x-6 gap-y-2.5 pt-1">
        <label className="flex items-center gap-2 text-sm cursor-pointer select-none">
          <Switch checked={store.hasOdds} onCheckedChange={store.setHasOdds} className="scale-90" />
          Has Odds
        </label>
        <label className="flex items-center gap-2 text-sm cursor-pointer select-none">
          <Switch checked={store.hasPredictions} onCheckedChange={store.setHasPredictions} className="scale-90" />
          With predictions
        </label>
        {SHOW_FAN_VOTE && (
          <label className="flex items-center gap-2 text-sm cursor-pointer select-none">
            <Switch checked={store.hasSofascore} onCheckedChange={store.setHasSofascore} className="scale-90" />
            With fan votes
          </label>
        )}
      </div>

      {/* Interactive toggleable quick presets */}
      <div className="flex flex-wrap gap-1.5 border-t pt-3">
        {QUICK_FILTERS.map((qf) => {
          const active = isPresetActive(qf.id)
          return (
            <button
              key={qf.id}
              type="button"
              onClick={() => togglePreset(qf)}
              className={cn(
                'inline-flex items-center rounded-full border px-2.5 py-1 text-xs font-medium transition-colors',
                active
                  ? 'border-primary bg-primary text-primary-foreground shadow-2xs'
                  : 'border-border bg-background text-foreground hover:bg-accent',
              )}
            >
              {qf.label}
            </button>
          )
        })}
      </div>

      {/* Apply / Done footer when inside drawer */}
      {embedded && onClose && (
        <div className="pt-2 border-t">
          <Button type="button" className="w-full" onClick={onClose}>
            {matchCount != null ? `Show ${matchCount} event${matchCount === 1 ? '' : 's'}` : 'Apply filters'}
          </Button>
        </div>
      )}
    </div>
  )

  if (embedded) return content
  return <Card className="p-4">{content}</Card>
}
