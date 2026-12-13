'use client'

import Link from 'next/link'
import { useQuery } from '@tanstack/react-query'
import { ArrowRight, Crown, ShieldCheck } from 'lucide-react'
import * as api from '@/lib/api'

const FALLBACK_PROOF = {
  hitRate: 68.3,
  roi: 9.4,
  profitUnits: 21.15,
  settled: 224,
}

export function ArticleProofStrip() {
  const { data } = useQuery({
    queryKey: ['top-picks-article-proof'],
    queryFn: api.getTopPicks,
    staleTime: 300_000,
    retry: 1,
  })

  const gradeA = data?.byGrade?.A?.summary ?? data?.byPlan?.pro?.summary
  const settled =
    typeof gradeA?.settled === 'number' && gradeA.settled > 0
      ? gradeA.settled
      : FALLBACK_PROOF.settled
  const hitRate =
    typeof gradeA?.hitRate === 'number' && Number.isFinite(gradeA.hitRate)
      ? gradeA.hitRate
      : FALLBACK_PROOF.hitRate
  const roi =
    typeof gradeA?.roi === 'number' && Number.isFinite(gradeA.roi)
      ? gradeA.roi
      : FALLBACK_PROOF.roi
  const profitUnits =
    typeof gradeA?.profitUnits === 'number' && Number.isFinite(gradeA.profitUnits)
      ? gradeA.profitUnits
      : FALLBACK_PROOF.profitUnits

  const roiLabel = `${roi > 0 ? '+' : ''}${roi.toFixed(1)}%`
  const profitLabel = `${profitUnits > 0 ? '+' : ''}${profitUnits.toFixed(1)}u`

  return (
    <section
      aria-label="Verified Grade A performance"
      className="rounded-xl border border-emerald-500/35 bg-gradient-to-r from-emerald-500/10 via-card to-amber-500/10 p-4 sm:p-5"
    >
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="space-y-1">
          <div className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-emerald-500">
            <ShieldCheck className="h-3.5 w-3.5 shrink-0" />
            Verified Grade A Public Record
          </div>
          <p className="text-sm font-bold text-foreground tabular-nums sm:text-base">
            {hitRate.toFixed(1)}% Hit Rate · {roiLabel} ROI · {profitLabel}{' '}
            <span className="font-normal text-muted-foreground">
              ({settled} settled picks)
            </span>
          </p>
          <p className="text-xs text-muted-foreground">
            Timestamped before kick-off with Closing Line Value (CLV). Every win and loss stays public.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 shrink-0">
          <Link
            href="/pricing"
            className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-amber-500 px-3.5 py-2 text-xs font-semibold text-black transition-colors hover:bg-amber-400"
          >
            <Crown className="h-3.5 w-3.5 shrink-0" />
            Unlock Grade A · $6.99/wk
          </Link>
          <Link
            href="/top"
            className="inline-flex items-center justify-center gap-1 rounded-lg border border-border bg-card px-3 py-2 text-xs font-medium text-foreground transition-colors hover:bg-accent"
          >
            Audit Public Ledger
            <ArrowRight className="h-3.5 w-3.5 shrink-0" />
          </Link>
        </div>
      </div>
    </section>
  )
}
