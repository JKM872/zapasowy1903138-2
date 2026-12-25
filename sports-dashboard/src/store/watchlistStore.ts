// ============================================================================
// Watchlist Store (Zustand + localStorage) – bookmark interesting matches
// without committing a bet/coupon, works instantly even without signing in.
// ============================================================================
'use client'

import { create } from 'zustand'
import { persist } from 'zustand/middleware'

export interface WatchlistItem {
  /** Stable key: `${sport}|${date}|${home}|${away}` (lowercased) */
  key: string
  homeTeam: string
  awayTeam: string
  sport: string
  league?: string | null
  date: string
  time?: string | null
  odds?: { home?: number | null; draw?: number | null; away?: number | null } | null
  pickLabel?: string | null
  pickOdds?: number | null
  grade?: string | null
  note?: string
  savedAt: string
}

export function watchlistKey(sport: string, date: string, homeTeam: string, awayTeam: string): string {
  return `${(sport || 'football').toLowerCase()}|${(date || '').slice(0, 10)}|${(homeTeam || '').trim().toLowerCase()}|${(awayTeam || '').trim().toLowerCase()}`
}

interface WatchlistState {
  items: WatchlistItem[]
  toggle: (item: Omit<WatchlistItem, 'key' | 'savedAt'>) => boolean
  remove: (key: string) => void
  updateNote: (key: string, note: string) => void
  clear: () => void
}

export const useWatchlistStore = create<WatchlistState>()(
  persist(
    (set, get) => ({
      items: [],

      toggle: (raw) => {
        const key = watchlistKey(raw.sport, raw.date, raw.homeTeam, raw.awayTeam)
        const exists = get().items.some((i) => i.key === key)
        if (exists) {
          set((s) => ({ items: s.items.filter((i) => i.key !== key) }))
          return false
        }
        const item: WatchlistItem = {
          ...raw,
          key,
          savedAt: new Date().toISOString(),
        }
        set((s) => ({ items: [item, ...s.items].slice(0, 150) }))
        return true
      },

      remove: (key) => set((s) => ({ items: s.items.filter((i) => i.key !== key) })),

      updateNote: (key, note) =>
        set((s) => ({
          items: s.items.map((i) => (i.key === key ? { ...i, note: note.slice(0, 140) } : i)),
        })),

      clear: () => set({ items: [] }),
    }),
    {
      name: 'pickly-watchlist-v1',
      merge: (persisted, current) => {
        const raw = (persisted as { items?: unknown } | null)?.items
        const items = Array.isArray(raw)
          ? raw.filter(
              (x): x is WatchlistItem =>
                Boolean(x) &&
                typeof x === 'object' &&
                typeof (x as WatchlistItem).key === 'string' &&
                typeof (x as WatchlistItem).homeTeam === 'string' &&
                typeof (x as WatchlistItem).awayTeam === 'string' &&
                typeof (x as WatchlistItem).sport === 'string',
            )
          : []
        return { ...current, items }
      },
    },
  ),
)
