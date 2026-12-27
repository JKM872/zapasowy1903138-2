// ============================================================================
// GradeBadge – shows a prediction's grade (A-F) with premium styling for A
// ============================================================================
'use client'

import { Crown } from 'lucide-react'
import { cn } from '@/lib/utils'

const GRADE_STYLES: Record<string, string> = {
  A: 'bg-amber-500 text-slate-950 border-amber-400',
  B: 'bg-ev-tint text-on-ev-tint border-ev-solid',
  C: 'bg-cobalt-tint text-on-cobalt-tint border-cobalt-solid',
  D: 'bg-panel text-muted-foreground border-border',
  F: 'bg-muted text-muted-foreground border-border',
}

interface Props {
  grade?: string | null
  className?: string
  size?: 'sm' | 'md'
}

export function GradeBadge({ grade, className, size = 'sm' }: Props) {
  if (!grade) return null
  const g = grade.trim().toUpperCase()
  const style = GRADE_STYLES[g] ?? GRADE_STYLES.F

  return (
    <span
      className={cn(
        'inline-flex items-center gap-0.5 rounded border font-bold tabular-nums',
        size === 'sm' ? 'px-1.5 py-0 text-[10px]' : 'px-2 py-0.5 text-xs',
        style,
        className,
      )}
      title={`Grade ${g}`}
    >
      {g === 'A' && <Crown className={size === 'sm' ? 'h-2.5 w-2.5' : 'h-3 w-3'} />}
      {g}
    </span>
  )
}
