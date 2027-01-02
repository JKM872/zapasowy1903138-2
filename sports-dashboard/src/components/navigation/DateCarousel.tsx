// ============================================================================
// DateCarousel – FlashScore-style date navigation
// ============================================================================
'use client'

import { ChevronLeft, ChevronRight, CalendarDays } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'
import { Calendar } from '@/components/ui/calendar'
import { cn } from '@/lib/utils'
import { useFilterStore } from '@/store/filterStore'
import { useLang } from '@/store/languageStore'
import {
  format,
  addDays,
  subDays,
  isToday,
  isTomorrow,
  isYesterday,
  startOfDay,
  isSameDay,
} from 'date-fns'
import { enGB, pl as plLocale } from 'date-fns/locale'

function getDateLabel(date: Date, isPl: boolean): string {
  if (isToday(date)) return isPl ? 'Dziś' : 'Today'
  if (isTomorrow(date)) return isPl ? 'Jutro' : 'Tomorrow'
  if (isYesterday(date)) return isPl ? 'Wczoraj' : 'Yesterday'
  return format(date, 'EEE', { locale: isPl ? plLocale : enGB })
}

function getMobileDateLabel(date: Date, isPl: boolean): string {
  if (isToday(date)) return isPl ? 'Dziś' : 'Today'
  if (isTomorrow(date)) return isPl ? 'Jutro' : 'Tmrw'
  if (isYesterday(date)) return isPl ? 'Wcz.' : 'Yest'
  return format(date, 'EEE', { locale: isPl ? plLocale : enGB })
}

export function DateCarousel() {
  const { date: filterDate, setDate } = useFilterStore()
  const { isPl } = useLang()
  const dfLocale = isPl ? plLocale : enGB

  // Centre date – use filter date if set, else today
  const centre = filterDate ? startOfDay(filterDate) : startOfDay(new Date())

  // Generate 5-day range centred on selection
  const days = Array.from({ length: 5 }, (_, i) => addDays(centre, i - 2))

  const goBack = () => setDate(subDays(centre, 1))
  const goForward = () => setDate(addDays(centre, 1))
  const selectDay = (d: Date) => {
    // Clicking "today" when already selected clears the date (show latest)
    if (isSameDay(d, centre) && isToday(d)) {
      setDate(null)
    } else {
      setDate(d)
    }
  }

  return (
    /* Solid opaque surface anchored below header — zero bleed-through while scrolling */
    <div className="sticky top-14 z-30 w-full border-b border-border bg-surface-lowest shadow-xs">
      <div className="mx-auto max-w-[1700px] px-1.5 sm:px-4">
        <div className="flex items-center justify-center gap-1 py-1">
          {/* Back arrow */}
          <Button
            variant="ghost"
            size="icon"
            className="h-8 w-8 shrink-0"
            onClick={goBack}
            aria-label={isPl ? 'Poprzedni dzień' : 'Previous day'}
          >
            <ChevronLeft className="h-4 w-4" />
          </Button>

          {/* Segmented date bar */}
          <div className="flex items-center gap-0.5 overflow-x-auto rounded-lg border border-border bg-panel p-0.5 scrollbar-none">
            {days.map((day) => {
              const isSelected = isSameDay(day, centre)
              const isTodayDate = isToday(day)

              return (
                <button
                  key={day.toISOString()}
                  type="button"
                  onClick={() => selectDay(day)}
                  className={cn(
                    'flex shrink-0 flex-col items-center whitespace-nowrap rounded-md px-2.5 py-1 text-xs transition-colors sm:min-w-[74px] sm:px-3.5 sm:py-1',
                    !isSelected && 'hover:bg-panel-hover',
                    isSelected && 'bg-primary text-primary-foreground font-bold',
                    !isSelected && isTodayDate && 'font-semibold text-foreground',
                    !isSelected && !isTodayDate && 'text-muted-foreground',
                  )}
                >
                  <span className="leading-tight sm:hidden">
                    {getMobileDateLabel(day, isPl)}
                  </span>
                  <span className="hidden leading-tight sm:inline">
                    {getDateLabel(day, isPl)}
                  </span>
                  <span className={cn(
                    'font-mono text-[10px] leading-tight tabular-nums',
                    isSelected ? 'text-primary-foreground/85' : 'text-muted-foreground/80',
                  )}>
                    {format(day, 'd MMM', { locale: dfLocale })}
                  </span>
                </button>
              )
            })}
          </div>

          {/* Forward arrow */}
          <Button
            variant="ghost"
            size="icon"
            className="h-8 w-8 shrink-0"
            onClick={goForward}
            aria-label={isPl ? 'Następny dzień' : 'Next day'}
          >
            <ChevronRight className="h-4 w-4" />
          </Button>

          {/* Calendar picker */}
          <Popover>
            <PopoverTrigger asChild>
              <Button variant="ghost" size="icon" className="h-8 w-8 shrink-0 sm:ml-1" aria-label={isPl ? 'Wybierz datę' : 'Pick date'}>
                <CalendarDays className="h-4 w-4" />
              </Button>
            </PopoverTrigger>
            <PopoverContent className="w-auto p-0" align="end">
              <Calendar
                mode="single"
                selected={filterDate ?? undefined}
                onSelect={(d) => {
                  if (d) setDate(d)
                }}
                initialFocus
              />
            </PopoverContent>
          </Popover>
        </div>
      </div>
    </div>
  )
}
