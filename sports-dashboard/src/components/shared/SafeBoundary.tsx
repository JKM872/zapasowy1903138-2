// ============================================================================
// SafeBoundary – Reusable React ErrorBoundary for widgets & match panels
// ============================================================================
'use client'

import { Component, type ErrorInfo, type ReactNode } from 'react'
import { AlertTriangle, RotateCcw } from 'lucide-react'
import { Button } from '@/components/ui/button'

interface Props {
  children: ReactNode
  fallbackTitle?: string
  compact?: boolean
}

interface State {
  hasError: boolean
}

export class SafeBoundary extends Component<Props, State> {
  state: State = { hasError: false }

  static getDerivedStateFromError(): State {
    return { hasError: true }
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error('[SafeBoundary] Caught render error:', error, info.componentStack)
  }

  private resetErrorBoundary = () => {
    this.setState({ hasError: false })
  }

  render() {
    if (this.state.hasError) {
      const title = this.props.fallbackTitle || 'This section ran into a display error'
      if (this.props.compact) {
        return (
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border/80 bg-muted/25 px-3 py-2.5 text-xs text-muted-foreground">
            <span className="inline-flex items-center gap-1.5">
              <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-amber-500" />
              {title}
            </span>
            <Button
              type="button"
              variant="outline"
              size="sm"
              className="h-7 gap-1 px-2.5 text-xs"
              onClick={this.resetErrorBoundary}
            >
              <RotateCcw className="h-3 w-3" />
              Retry
            </Button>
          </div>
        )
      }
      return (
        <div className="mx-auto my-6 max-w-lg rounded-xl border border-border bg-card p-6 text-center space-y-3">
          <div className="mx-auto flex h-10 w-10 items-center justify-center rounded-full bg-amber-500/15 text-amber-500">
            <AlertTriangle className="h-5 w-5" />
          </div>
          <p className="text-sm font-semibold text-foreground">{title}</p>
          <p className="text-xs text-muted-foreground">
            The rest of the page is still working normally. Try reloading this section.
          </p>
          <Button
            type="button"
            variant="outline"
            size="sm"
            className="gap-1.5"
            onClick={this.resetErrorBoundary}
          >
            <RotateCcw className="h-3.5 w-3.5" />
            Retry
          </Button>
        </div>
      )
    }
    return this.props.children
  }
}
