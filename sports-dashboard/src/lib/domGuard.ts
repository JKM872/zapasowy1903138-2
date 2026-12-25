// ============================================================================
// Client DOM & ChunkLoadError Recovery Guards
// 1. Prevents React crashes (DOMException: NotFoundError) caused by browser
//    auto-translation extensions (e.g. Chrome Google Translate wrapping text
//    nodes in <font> elements during live updates).
// 2. Recovers once automatically from stale JS chunk errors after a deploy.
// ============================================================================
'use client'

const CHUNK_RELOAD_KEY = 'pickly-chunk-reload-ts'
const CHUNK_RELOAD_COOLDOWN_MS = 15_000

let guardsInstalled = false

export function isChunkLoadError(err: unknown): boolean {
  if (!err) return false
  const name = typeof (err as { name?: unknown }).name === 'string'
    ? (err as { name: string }).name
    : ''
  const message = typeof err === 'string'
    ? err
    : typeof (err as { message?: unknown }).message === 'string'
      ? (err as { message: string }).message
      : ''
  const combined = `${name} ${message}`
  return (
    combined.includes('ChunkLoadError') ||
    combined.includes('Loading chunk') ||
    combined.includes('Loading CSS chunk') ||
    combined.includes('Failed to fetch dynamically imported module')
  )
}

export function attemptChunkRecovery(): boolean {
  if (typeof window === 'undefined') return false
  try {
    const last = Number(window.sessionStorage.getItem(CHUNK_RELOAD_KEY) || '0')
    const now = Date.now()
    if (Number.isFinite(last) && now - last < CHUNK_RELOAD_COOLDOWN_MS) {
      return false
    }
    window.sessionStorage.setItem(CHUNK_RELOAD_KEY, String(now))
    window.location.reload()
    return true
  } catch {
    return false
  }
}

export function installClientGuards(): void {
  if (typeof window === 'undefined' || guardsInstalled) return
  guardsInstalled = true

  // Guard Node.prototype.removeChild against external DOM mutations (Google Translate)
  if (typeof Node === 'function' && Node.prototype) {
    const originalRemoveChild = Node.prototype.removeChild
    Node.prototype.removeChild = function <T extends Node>(this: Node, child: T): T {
      if (child && child.parentNode !== this) {
        if (typeof console !== 'undefined' && console.debug) {
          console.debug('[domGuard] Skipped removeChild on detached/translated node')
        }
        return child
      }
      return originalRemoveChild.call(this, child) as T
    }

    const originalInsertBefore = Node.prototype.insertBefore
    Node.prototype.insertBefore = function <T extends Node>(
      this: Node,
      newNode: T,
      referenceNode: Node | null,
    ): T {
      if (referenceNode && referenceNode.parentNode !== this) {
        if (typeof console !== 'undefined' && console.debug) {
          console.debug('[domGuard] Skipped insertBefore with detached/translated reference node')
        }
        return newNode
      }
      return originalInsertBefore.call(this, newNode, referenceNode) as T
    }
  }

  // One-shot recovery when a browser holds old HTML pointing to replaced chunks
  window.addEventListener('error', (event) => {
    if (isChunkLoadError(event?.error) || isChunkLoadError(event?.message)) {
      attemptChunkRecovery()
    }
  })

  window.addEventListener('unhandledrejection', (event) => {
    if (isChunkLoadError(event?.reason)) {
      attemptChunkRecovery()
    }
  })
}
