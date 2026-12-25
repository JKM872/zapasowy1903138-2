'use client'

import { useState, type FormEvent } from 'react'
import { useRouter, useSearchParams } from 'next/navigation'
import { ArrowLeft, History, Search } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { SPORTS, getSportConfig } from '@/lib/constants'
import { teamHref } from '@/lib/api'
import { TeamHistoryCard } from '@/components/match/TeamHistoryPanel'

function TeamSearchForm({ initialName, initialSport }: { initialName: string; initialSport: string }) {
  const router = useRouter()
  const [draftName, setDraftName] = useState(initialName)
  const [draftSport, setDraftSport] = useState(initialSport)

  function submit(e: FormEvent) {
    e.preventDefault()
    const n = draftName.trim()
    if (n) router.push(teamHref(n, draftSport))
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-2 sm:flex-row sm:items-end" role="search" aria-label="Find a team">
      <div className="min-w-0 flex-1">
        <label htmlFor="team-name" className="mb-1 block text-xs text-muted-foreground">Team or player</label>
        <Input
          id="team-name"
          value={draftName}
          maxLength={80}
          onChange={e => setDraftName(e.target.value)}
          placeholder="e.g. Legia Warszawa or Djokovic N."
          className="w-full"
        />
      </div>
      <div className="w-full sm:w-44">
        <label htmlFor="team-sport" className="mb-1 block text-xs text-muted-foreground">Sport</label>
        <select
          id="team-sport"
          value={draftSport}
          onChange={e => setDraftSport(e.target.value)}
          className="h-9 w-full rounded-md border bg-background px-2 text-sm"
        >
          {SPORTS.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}
        </select>
      </div>
      <Button type="submit" size="sm" className="h-9 w-full shrink-0 sm:w-auto">
        <Search className="mr-1.5 h-4 w-4" /> Show history
      </Button>
    </form>
  )
}

export function TeamView() {
  const params = useSearchParams()
  const router = useRouter()
  const name = (params.get('name') ?? '').trim()
  const sport = (params.get('sport') ?? 'football').trim() || 'football'

  function handleBack() {
    if (typeof window !== 'undefined' && window.history.length > 1) router.back()
    else router.push('/')
  }

  return (
    <div className="mx-auto min-w-0 max-w-3xl space-y-5 px-3 py-5 sm:px-4 sm:py-6">
      <div>
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={handleBack}
          className="mb-3 h-8 gap-1.5 whitespace-nowrap px-2.5 text-xs font-semibold"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back
        </Button>
        <h1 className="flex items-center gap-2 text-2xl font-bold tracking-tight sm:text-3xl">
          <History className="h-6 w-6 shrink-0 text-primary" />
          Team history
        </h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Last results, form, home and away record and our Top Picks record, from our stored match results
          (last 400 days).
        </p>
      </div>

      <TeamSearchForm key={`${sport}|${name}`} initialName={name} initialSport={sport} />

      {name ? (
        <>
          <p className="text-xs text-muted-foreground">{getSportConfig(sport).name}</p>
          <TeamHistoryCard key={`${sport}|${name}`} name={name} sport={sport} limit={30} />
          <p className="text-xs text-muted-foreground">
            Past results do not predict future results. Scores are shown with this team first.
          </p>
        </>
      ) : (
        <p className="text-sm text-muted-foreground">
          Enter a team or player, or open a team from a match or from Top Picks.
        </p>
      )}
    </div>
  )
}
