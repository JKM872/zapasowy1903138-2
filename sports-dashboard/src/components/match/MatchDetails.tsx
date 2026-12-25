// ============================================================================
// MatchDetails – Backwards-compatible Dialog wrapper around MatchDetailView
// ============================================================================
'use client'

import { Dialog, DialogContent, DialogTitle } from '@/components/ui/dialog'
import { MatchDetailView } from './MatchDetailView'
import type { LiveScore, Match } from '@/lib/types'

interface Props {
  match: Match | null
  open: boolean
  onOpenChange: (open: boolean) => void
  liveScore?: LiveScore | null
}

export function MatchDetails({ match, open, onOpenChange, liveScore }: Props) {
  if (!match) return null
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="w-full max-w-[calc(100%-1rem)] sm:max-w-3xl max-h-[90dvh] overflow-y-auto p-0 scrollbar-thin">
        <DialogTitle className="sr-only">
          {match.locked ? 'Locked Grade A Event' : `${match.homeTeam} vs ${match.awayTeam}`}
        </DialogTitle>
        <MatchDetailView
          match={match}
          liveScore={liveScore}
          backLabel="Close"
          onBack={() => onOpenChange(false)}
          inDialog
        />
      </DialogContent>
    </Dialog>
  )
}
