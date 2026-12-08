// ============================================================================
// Odds Format Store – 5 global formats:
// DEC (Europe/Global) · HK (Hong Kong/Asia) · MY (Malay/SE Asia) ·
// UK (Fractional UK/IE) · US (American US/CA)
// Synced via useSyncExternalStore + localStorage so all views update live.
// ============================================================================
'use client'

import { useSyncExternalStore } from 'react'

export type OddsFormat = 'dec' | 'hk' | 'my' | 'uk' | 'us'

export const ODDS_FORMAT_OPTIONS: {
  id: OddsFormat
  short: string
  label: string
  example: string
}[] = [
  { id: 'dec', short: 'DEC', label: 'Decimal (EU / Global)', example: '2.10' },
  { id: 'hk', short: 'HK', label: 'Hong Kong (Asia)', example: '1.10' },
  { id: 'my', short: 'MY', label: 'Malay (SE Asia)', example: '-0.91' },
  { id: 'uk', short: 'UK', label: 'Fractional (UK / IE)', example: '11/10' },
  { id: 'us', short: 'US', label: 'American (US / CA)', example: '+110' },
]

const VALID_FORMATS: ReadonlySet<string> = new Set(ODDS_FORMAT_OPTIONS.map((o) => o.id))

const STORAGE_KEY = 'picklypro-odds-format'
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
    const raw = window.localStorage.getItem(STORAGE_KEY) ?? ''
    return VALID_FORMATS.has(raw) ? (raw as OddsFormat) : 'dec'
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

/** Convert decimal odds (2.10, 1.80) into Hong Kong odds (1.10, 0.80). */
export function decimalToHongKong(dec: number): string {
  if (!Number.isFinite(dec) || dec <= 1.0) return '-'
  return (dec - 1).toFixed(2)
}

/** Convert decimal odds (1.80 -> 0.80, 2.00 -> 1.00, 2.10 -> -0.91) into Malay odds. */
export function decimalToMalay(dec: number): string {
  if (!Number.isFinite(dec) || dec <= 1.0) return '-'
  if (Math.abs(dec - 2.0) < 1e-9) return '1.00'
  if (dec < 2.0) return (dec - 1).toFixed(2)
  return (-1 / (dec - 1)).toFixed(2)
}

function gcd(a: number, b: number): number {
  let x = Math.abs(a)
  let y = Math.abs(b)
  while (y !== 0) {
    const t = y
    y = x % y
    x = t
  }
  return x || 1
}

/** Convert decimal odds (2.10 -> 11/10, 1.80 -> 4/5, 1.50 -> 1/2) into UK fractional odds. */
export function decimalToFractional(dec: number): string {
  if (!Number.isFinite(dec) || dec <= 1.0) return '-'
  const target = dec - 1
  let bestNum = 1
  let bestDen = 1
  let bestErr = Infinity
  for (let den = 1; den <= 20; den++) {
    const num = Math.max(1, Math.round(target * den))
    const err = Math.abs(num / den - target)
    if (err < bestErr - 1e-9) {
      bestErr = err
      bestNum = num
      bestDen = den
    }
  }
  const d = gcd(bestNum, bestDen)
  return `${bestNum / d}/${bestDen / d}`
}

/** Format numeric odds according to the active format ('dec' | 'hk' | 'my' | 'uk' | 'us'). */
export function formatOddsValue(v: number | null | undefined, fmt: OddsFormat = 'dec'): string {
  if (v == null || !Number.isFinite(v) || v <= 1.0) return '-'
  switch (fmt) {
    case 'hk':
      return decimalToHongKong(v)
    case 'my':
      return decimalToMalay(v)
    case 'uk':
      return decimalToFractional(v)
    case 'us':
      return decimalToAmerican(v)
    case 'dec':
    default:
      return v.toFixed(2)
  }
}

export function useOddsFormat() {
  const format = useSyncExternalStore(
    subscribeOddsFormat,
    getOddsFormatSnapshot,
    getOddsFormatServerSnapshot,
  )
  const toggle = () => {
    const idx = ODDS_FORMAT_OPTIONS.findIndex((o) => o.id === format)
    const next = ODDS_FORMAT_OPTIONS[(idx + 1) % ODDS_FORMAT_OPTIONS.length]
    setOddsFormat(next.id)
  }
  const fmtOdds = (v: number | null | undefined) => formatOddsValue(v, format)
  return { format, setFormat: setOddsFormat, toggle, fmtOdds }
}
