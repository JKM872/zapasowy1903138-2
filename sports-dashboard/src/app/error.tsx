// ============================================================================
// App-level Next.js Error Boundary with automatic ChunkLoadError recovery
// ============================================================================
'use client'

import { useEffect } from 'react'
import Link from 'next/link'
import { AlertTriangle, Home, RefreshCw, RotateCcw } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { attemptChunkRecovery, isChunkLoadError } from '@/lib/domGuard'

export default function AppError({
  error,
  reset,
}: {
  error: Error & { digest?: string }
  reset: () => void
}) {
  useEffect(() => {
    console.error('[AppError]', error)
    if (isChunkLoadError(error)) {
      attemptChunkRecovery()
    }
  }, [error])

  const detail = [error?.name, error?.message, error?.digest].filter(Boolean).join(' · ')

  return (
    <div className="mx-auto flex min-h-[60vh] max-w-lg flex-col items-center justify-center px-4 py-12 text-center">
      <div className="w-full space-y-4 rounded-2xl border border-border bg-card p-6 shadow-sm">
        <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-amber-500/15 text-amber-500">
          <AlertTriangle className="h-6 w-6" />
        </div>
        <div className="space-y-1.5">
          <h1 className="text-lg font-bold tracking-tight text-foreground">
            Something went wrong loading this view
          </h1>
          <p className="text-xs leading-relaxed text-muted-foreground sm:text-sm">
            This usually happens after a fresh update or if browser auto-translate modified the page while live scores refreshed.
          </p>
        </div>
        <div className="flex flex-wrap items-center justify-center gap-2 pt-1">
          <Button type="button" size="sm" onClick={reset} className="gap-1.5">
            <RotateCcw className="h-3.5 w-3.5" />
            Try again
          </Button>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => window.location.reload()}
            className="gap-1.5"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Reload page
          </Button>
          <Button asChild variant="ghost" size="sm" className="gap-1.5">
            <Link href="/">
              <Home className="h-3.5 w-3.5" />
              Back to Home
            </Link>
          </Button>
        </div>
        {detail && (
          <details className="rounded-lg border bg-muted/30 px-3 py-2 text-left text-[11px] text-muted-foreground">
            <summary className="cursor-pointer font-medium">Technical details</summary>
            <p className="mt-1.5 break-words font-mono">{detail}</p>
          </details>
        )}
      </div>
    </div>
  )
}
