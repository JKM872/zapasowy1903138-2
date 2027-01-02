// ============================================================================
// PicklyPro Winter Holiday Edition master switch & preference helpers
// Set FESTIVE_HOLIDAY_ENABLED = false after the holidays to remove all
// Christmas ornaments, snowfall, ribbons, and seasonal accents in one edit.
// ============================================================================

export const FESTIVE_HOLIDAY_ENABLED = false

export const HOLIDAY_PROMO = {
  code: 'HOLIDAY50',
  discountPct: 50,
  expiresIso: '2027-01-01T23:59:59Z',
  validUntilLabel: 'Jan 1',
} as const

export function isHolidayPromoActive(): boolean {
  if (!FESTIVE_HOLIDAY_ENABLED) return false
  return Date.now() <= Date.parse(HOLIDAY_PROMO.expiresIso)
}

export const FESTIVE_SNOW_KEY = 'pickly-festive-snow'
export const FESTIVE_SNOW_EVENT = 'pickly-festive-snow-change'

export const FESTIVE_BANNER_DISMISSED_KEY = 'pickly-festive-banner-dismissed-2026'
export const FESTIVE_BANNER_EVENT = 'pickly-festive-banner-change'

export function subscribeFestiveSnow(cb: () => void): () => void {
  if (typeof window === 'undefined') return () => {}
  window.addEventListener(FESTIVE_SNOW_EVENT, cb)
  window.addEventListener('storage', cb)
  return () => {
    window.removeEventListener(FESTIVE_SNOW_EVENT, cb)
    window.removeEventListener('storage', cb)
  }
}

export function getFestiveSnowSnapshot(): boolean {
  try {
    return window.localStorage.getItem(FESTIVE_SNOW_KEY) !== '0'
  } catch {
    return true
  }
}

export function getFestiveSnowServerSnapshot(): boolean {
  return true
}

export function toggleFestiveSnow(): void {
  const next = !getFestiveSnowSnapshot()
  try {
    window.localStorage.setItem(FESTIVE_SNOW_KEY, next ? '1' : '0')
  } catch {
    // Ignore storage restrictions
  }
  window.dispatchEvent(new Event(FESTIVE_SNOW_EVENT))
}

export function subscribeFestiveBanner(cb: () => void): () => void {
  if (typeof window === 'undefined') return () => {}
  window.addEventListener(FESTIVE_BANNER_EVENT, cb)
  window.addEventListener('storage', cb)
  return () => {
    window.removeEventListener(FESTIVE_BANNER_EVENT, cb)
    window.removeEventListener('storage', cb)
  }
}

export function getFestiveBannerDismissedSnapshot(): boolean {
  try {
    return window.localStorage.getItem(FESTIVE_BANNER_DISMISSED_KEY) === '1'
  } catch {
    return false
  }
}

export function getFestiveBannerDismissedServerSnapshot(): boolean {
  return false
}

export function dismissFestiveBanner(): void {
  try {
    window.localStorage.setItem(FESTIVE_BANNER_DISMISSED_KEY, '1')
  } catch {
    // Ignore storage restrictions
  }
  window.dispatchEvent(new Event(FESTIVE_BANNER_EVENT))
}
