// ============================================================================
// Live Watch Store (Zustand + localStorage) – pin up to 10 live matches
// and configure browser notifications / synthesized goal chime ($0 cost).
// ============================================================================
'use client'

import { create } from 'zustand'
import { persist } from 'zustand/middleware'

const MAX_WATCHED_LIVE = 10

interface LiveWatchState {
  watchedIds: string[]
  soundEnabled: boolean
  notificationsEnabled: boolean
  toggleWatch: (eventId: string) => boolean
  unwatch: (eventId: string) => void
  clearWatched: () => void
  setSoundEnabled: (v: boolean) => void
  setNotificationsEnabled: (v: boolean) => void
}

export const useLiveWatchStore = create<LiveWatchState>()(
  persist(
    (set, get) => ({
      watchedIds: [],
      soundEnabled: true,
      notificationsEnabled: false,

      toggleWatch: (eventId) => {
        const id = String(eventId || '').trim()
        if (!id) return false
        const cur = get().watchedIds
        if (cur.includes(id)) {
          set({ watchedIds: cur.filter((x) => x !== id) })
          return false
        }
        set({ watchedIds: [id, ...cur].slice(0, MAX_WATCHED_LIVE) })
        return true
      },

      unwatch: (eventId) =>
        set((s) => ({ watchedIds: s.watchedIds.filter((x) => x !== eventId) })),

      clearWatched: () => set({ watchedIds: [] }),

      setSoundEnabled: (v) => set({ soundEnabled: v }),

      setNotificationsEnabled: (v) => set({ notificationsEnabled: v }),
    }),
    {
      name: 'pickly-live-watch-v1',
      merge: (persisted, current) => {
        const p = persisted as Partial<LiveWatchState> | null
        const watchedIds = Array.isArray(p?.watchedIds)
          ? p.watchedIds.filter((x): x is string => typeof x === 'string' && x.trim().length > 0).slice(0, MAX_WATCHED_LIVE)
          : []
        return {
          ...current,
          watchedIds,
          soundEnabled: typeof p?.soundEnabled === 'boolean' ? p.soundEnabled : current.soundEnabled,
          notificationsEnabled: typeof p?.notificationsEnabled === 'boolean' ? p.notificationsEnabled : current.notificationsEnabled,
        }
      },
    },
  ),
)
