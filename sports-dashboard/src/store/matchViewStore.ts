// ============================================================================
// Match View Store – instant handoff into /match with sessionStorage fallback
// ============================================================================
'use client'

import { create } from 'zustand'
import type { LiveScore, Match } from '@/lib/types'

const STORAGE_KEY = 'pickly-match-view-v1'

interface MatchViewSnapshot {
  match: Match | null
  liveScore: LiveScore | null
  from: string | null
  fromSport: string | null
}

function writeSession(snap: MatchViewSnapshot | null): void {
  if (typeof window === 'undefined') return
  try {
    if (!snap) window.sessionStorage.removeItem(STORAGE_KEY)
    else window.sessionStorage.setItem(STORAGE_KEY, JSON.stringify(snap))
  } catch {
    // ignore storage errors in private mode / quota
  }
}

export function readMatchViewSession(): MatchViewSnapshot | null {
  if (typeof window === 'undefined') return null
  try {
    const raw = window.sessionStorage.getItem(STORAGE_KEY)
    if (!raw) return null
    const parsed = JSON.parse(raw) as MatchViewSnapshot
    return parsed && parsed.match ? parsed : null
  } catch {
    return null
  }
}

interface MatchViewState extends MatchViewSnapshot {
  setMatchView: (
    match: Match,
    liveScore?: LiveScore | null,
    meta?: { from?: string; fromSport?: string },
  ) => void
  clearMatchView: () => void
}

export const useMatchViewStore = create<MatchViewState>((set) => ({
  match: null,
  liveScore: null,
  from: null,
  fromSport: null,
  setMatchView: (match, liveScore = null, meta) => {
    const snap: MatchViewSnapshot = {
      match,
      liveScore,
      from: meta?.from ?? null,
      fromSport: meta?.fromSport ?? null,
    }
    writeSession(snap)
    set(snap)
  },
  clearMatchView: () => {
    writeSession(null)
    set({ match: null, liveScore: null, from: null, fromSport: null })
  },
}))
