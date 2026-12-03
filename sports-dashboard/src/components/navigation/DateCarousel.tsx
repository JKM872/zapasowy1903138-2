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
import { enGB } from 'date-fns/locale'

function getDateLabel(date: Date): string {
  if (isToday(date)) return 'Today'
  if (isTomorrow(date)) return 'Tomorrow'
  if (isYesterday(date)) return 'Yesterday'
  return format(date, 'EEE', { locale: enGB })
}

function getMobileDateLabel(date: Date): string {
  if (isToday(date)) return 'Today'
  if (isTomorrow(date)) return 'Tmrw'
  if (isYesterday(date)) return 'Yest'
  return format(date, 'EEE', { locale: enGB })
}

export function DateCarousel() {
  const { date: filterDate, setDate } = useFilterStore()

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
    /* Sits directly under the 56px header now that the sport tabs moved into the
       sidebar, so it anchors at top-14 rather than top-[100px]. */
    <div className="sticky top-14 z-30 w-full border-b border-border bg-card/95 backdrop-blur supports-[backdrop-filter]:bg-card/85">
      <div className="mx-auto max-w-[1700px] px-1.5 sm:px-4">
        <div className="flex items-center justify-center gap-0.5 py-1.5 sm:gap-1">
          {/* Back arrow */}
          <Button
            variant="ghost"
            size="icon"
            className="h-8 w-8 shrink-0"
            onClick={goBack}
            aria-label="Previous day"
          >
            <ChevronLeft className="h-4 w-4" />
          </Button>

          {/* Date buttons – compact 2-line pills, zero native horizontal scrollbar */}
          <div className="flex items-center gap-1 overflow-x-auto scrollbar-none">
            {days.map((day) => {
              const isSelected = isSameDay(day, centre)
              const isTodayDate = isToday(day)

              return (
                <button
                  key={day.toISOString()}
                  onClick={() => selectDay(day)}
                  className={cn(
                    'flex shrink-0 flex-col items-center whitespace-nowrap rounded-lg px-2.5 py-1 text-xs transition-colors sm:min-w-[74px] sm:px-3.5 sm:py-1.5',
                    'hover:bg-accent',
                    isSelected && 'bg-primary text-primary-foreground shadow-xs hover:bg-primary/90',
                    !isSelected && isTodayDate && 'font-semibold text-foreground',
                    !isSelected && !isTodayDate && 'text-muted-foreground',
                  )}
                >
                  <span className="font-medium leading-tight sm:hidden">
                    {getMobileDateLabel(day)}
                  </span>
                  <span className="hidden font-medium leading-tight sm:inline">
                    {getDateLabel(day)}
                  </span>
                  <span className={cn(
                    'text-[10px] leading-tight tabular-nums',
                    isSelected ? 'text-primary-foreground/80' : 'text-muted-foreground/80',
                  )}>
                    {format(day, 'd MMM', { locale: enGB })}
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
            aria-label="Next day"
          >
            <ChevronRight className="h-4 w-4" />
          </Button>

          {/* Calendar picker */}
          <Popover>
            <PopoverTrigger asChild>
              <Button variant="ghost" size="icon" className="h-8 w-8 shrink-0 sm:ml-1" aria-label="Pick date">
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
