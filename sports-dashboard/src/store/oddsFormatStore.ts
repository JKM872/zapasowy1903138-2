// ============================================================================
// Odds Format Store – DEC (European decimal) ↔ US (American moneyline)
// Synced via useSyncExternalStore + localStorage so all views update live.
// ============================================================================
'use client'

import { useSyncExternalStore } from 'react'

export type OddsFormat = 'dec' | 'us'

const STORAGE_KEY = 'pickly-odds-format'
const CHANGE_EVENT = 'pickly-odds-format-change'

function subscribeOddsFormat(cb: () => void) {
  window.addEventListener(CHANGE_EVENT, cb)
  window.addEventListener('storage', cb)
  return () => {
    window.removeEventListener(CHANGE_EVENT, cb)
    window.removeEventListener('storage', cb)
  }
}

function getOddsFormatSnapshot(): OddsFormat {
  try {
    return window.localStorage.getItem(STORAGE_KEY) === 'us' ? 'us' : 'dec'
  } catch {
    return 'dec'
  }
}

function getOddsFormatServerSnapshot(): OddsFormat {
  return 'dec'
}

export function setOddsFormat(fmt: OddsFormat): void {
  try {
    window.localStorage.setItem(STORAGE_KEY, fmt)
  } catch {
    // ignore storage restrictions
  }
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new Event(CHANGE_EVENT))
  }
}

/** Convert decimal odds (e.g. 2.10, 1.80) into American moneyline string (+110, -125). */
export function decimalToAmerican(dec: number): string {
  if (!Number.isFinite(dec) || dec <= 1.0) return '-'
  if (dec >= 2.0) {
    return `+${Math.round((dec - 1) * 100)}`
  }
  return `-${Math.round(100 / (dec - 1))}`
}

/** Format numeric odds according to the active format ('dec' or 'us'). */
export function formatOddsValue(v: number | null | undefined, fmt: OddsFormat = 'dec'): string {
  if (v == null || !Number.isFinite(v)) return '-'
  if (fmt === 'us') return decimalToAmerican(v)
  return v.toFixed(2)
}

export function useOddsFormat() {
  const format = useSyncExternalStore(
    subscribeOddsFormat,
    getOddsFormatSnapshot,
    getOddsFormatServerSnapshot,
  )
  const toggle = () => setOddsFormat(format === 'dec' ? 'us' : 'dec')
  const fmtOdds = (v: number | null | undefined) => formatOddsValue(v, format)
  return { format, setFormat: setOddsFormat, toggle, fmtOdds }
}
