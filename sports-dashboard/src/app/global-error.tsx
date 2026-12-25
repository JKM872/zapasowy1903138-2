// ============================================================================
// Root Global Error Boundary (self-contained, zero dependency on AppShell)
// ============================================================================
'use client'

import { useEffect } from 'react'

export default function GlobalError({
  error,
}: {
  error: Error & { digest?: string }
  reset: () => void
}) {
  useEffect(() => {
    try {
      const msg = `${error?.name || ''} ${error?.message || ''}`
      const isChunk =
        msg.includes('ChunkLoadError') ||
        msg.includes('Loading chunk') ||
        msg.includes('Loading CSS chunk') ||
        msg.includes('Failed to fetch dynamically imported module')
      if (isChunk && typeof window !== 'undefined') {
        const key = 'pickly-chunk-reload-ts'
        const last = Number(window.sessionStorage.getItem(key) || '0')
        if (!Number.isFinite(last) || Date.now() - last >= 15_000) {
          window.sessionStorage.setItem(key, String(Date.now()))
          window.location.reload()
        }
      }
    } catch {
      // ignore storage errors
    }
  }, [error])

  return (
    <html lang="en">
      <body
        style={{
          margin: 0,
          minHeight: '100vh',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          backgroundColor: '#0b101b',
          color: '#f8fafc',
          fontFamily: 'system-ui, -apple-system, sans-serif',
          padding: '16px',
        }}
      >
        <div
          style={{
            maxWidth: '420px',
            width: '100%',
            borderRadius: '14px',
            border: '1px solid rgba(255,255,255,0.12)',
            backgroundColor: '#131b2c',
            padding: '24px',
            textAlign: 'center',
          }}
        >
          <h1 style={{ margin: '0 0 8px', fontSize: '18px', fontWeight: 700 }}>
            PicklyPro needed a quick reload
          </h1>
          <p style={{ margin: '0 0 18px', fontSize: '13px', lineHeight: 1.5, color: '#94a3b8' }}>
            A client-side error occurred while loading this page. Reloading usually resolves it right away.
          </p>
          <div style={{ display: 'flex', gap: '8px', justifyContent: 'center', flexWrap: 'wrap' }}>
            <button
              type="button"
              onClick={() => window.location.reload()}
              style={{
                border: 'none',
                borderRadius: '8px',
                backgroundColor: '#10b981',
                color: '#052e16',
                fontWeight: 700,
                fontSize: '13px',
                padding: '9px 16px',
                cursor: 'pointer',
              }}
            >
              Reload page
            </button>
            <button
              type="button"
              onClick={() => {
                window.location.href = '/'
              }}
              style={{
                border: '1px solid rgba(255,255,255,0.2)',
                borderRadius: '8px',
                backgroundColor: 'transparent',
                color: '#f8fafc',
                fontWeight: 600,
                fontSize: '13px',
                padding: '9px 16px',
                cursor: 'pointer',
              }}
            >
              Back to Home
            </button>
          </div>
        </div>
      </body>
    </html>
  )
}
