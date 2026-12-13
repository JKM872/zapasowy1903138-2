'use client'

import { API_BASE_URL } from './constants'

export type FunnelEventName =
  | 'pricing_view'
  | 'checkout_click'
  | 'billing_portal_click'
  | 'paywall_cta_click'
  | 'newsletter_submit'
  | 'calculator_used'
  | 'league_hub_click'

export function trackFunnelEvent(
  event: FunnelEventName,
  meta?: Record<string, string | number | boolean>,
  source?: string,
): void {
  if (typeof window === 'undefined') return
  try {
    const payload = JSON.stringify({
      event,
      pagePath: window.location.pathname || '/',
      source: source || 'web',
      meta: meta || {},
    })
    void fetch(`${API_BASE_URL}/api/analytics/event`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: payload,
      keepalive: true,
    }).catch(() => {
      // Never surface analytics network errors to readers
    })
  } catch {
    // Ignore client-side serialization errors
  }
}
