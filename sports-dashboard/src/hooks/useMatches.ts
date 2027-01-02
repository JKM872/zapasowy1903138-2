// ============================================================================
// SPORTS DASHBOARD - React‑Query hooks
// ============================================================================
'use client'
import { useQuery, useInfiniteQuery, useMutation, useQueryClient, keepPreviousData } from '@tanstack/react-query'
import { format } from 'date-fns'
import * as api from '@/lib/api'
import { useFilterStore } from '@/store/filterStore'
import { useAuthStore } from '@/store/authStore'
import { useSubscription } from '@/hooks/useSubscription'

// Module-level per-date full sportCounts cache so clicking a single sport
// doesn't shrink the "All Sports" total in SportSidebar (and avoids ref reads in render).
const _fullSportCountsByDate = new Map<string, Record<string, number>>()

export function useMatches() {
  const { sport, date, search, gradeFilter } = useFilterStore()
  const initialized = useAuthStore((s) => s.initialized)
  const userId = useAuthStore((s) => s.user?.id ?? 'anon')
  const hasToken = useAuthStore((s) => Boolean(s.token || s.session?.access_token))
  // No date picked = the "Today" tab the carousel highlights. Asking the API
  // for "latest" returned tomorrow's still-empty day ("No events").
  const dateStr = format(date ?? new Date(), 'yyyy-MM-dd')

  const q = useInfiniteQuery({
    // userId + hasToken in the key and enabled: initialized so matches never fire
    // an anonymous request before Firebase/Supabase finishes hydrating the session.
    queryKey: ['matches', sport, dateStr ?? 'latest', search, gradeFilter ?? 'all', userId, hasToken],
    queryFn: async ({ pageParam }) => {
      const res = await api.getMatches({
        sport,
        date: dateStr,
        search,
        grade: gradeFilter === 'A' ? 'A' : undefined,
        page: pageParam,
        per_page: 200,
        sort: 'board',
      })
      if (sport === 'all' && !search && gradeFilter !== 'A' && res.sportCounts && Object.keys(res.sportCounts).length > 0) {
        _fullSportCountsByDate.set(dateStr, res.sportCounts)
      }
      return res
    },
    enabled: initialized,
    placeholderData: keepPreviousData,
    initialPageParam: 1,
    getNextPageParam: (last) => {
      const m = last.meta
      return m && m.pages && m.page < m.pages ? m.page + 1 : undefined
    },
    staleTime: 60_000,          // 1 min
    refetchInterval: 300_000,   // 5 min background refresh
  })
  const pages = q.data?.pages ?? []
  const first = pages[0]
  const rows = pages.flatMap((p) => p.data ?? [])
  const apiCounts = first?.sportCounts ?? {}
  const cachedFull = _fullSportCountsByDate.get(dateStr)
  const mergedSportCounts =
    cachedFull && Object.keys(cachedFull).length > Object.keys(apiCounts).length
      ? { ...cachedFull, ...apiCounts }
      : apiCounts

  return {
    data: first ? { ...first, sportCounts: mergedSportCounts, data: rows } : undefined,
    total: first?.meta?.total ?? rows.length,
    isLoading: !initialized || (q.isLoading && !q.data),
    isFetching: q.isFetching,
    isError: q.isError,
    error: q.error,
    fetchNextPage: q.fetchNextPage,
    hasNextPage: !!q.hasNextPage,
    isFetchingNextPage: q.isFetchingNextPage,
  }
}

export function useGradeAMatches(params?: { date?: string; sport?: string }) {
  const initialized = useAuthStore((s) => s.initialized)
  const userId = useAuthStore((s) => s.user?.id ?? 'anon')
  const hasToken = useAuthStore((s) => Boolean(s.token || s.session?.access_token))
  const { isSubscriber: subActive } = useSubscription()
  return useQuery({
    queryKey: ['grade-a', params?.date ?? 'latest', params?.sport ?? 'all', userId, hasToken, subActive ? 'pro' : 'free'],
    queryFn: () => api.getGradeAMatches(params),
    enabled: initialized,
    staleTime: 60_000,
    refetchInterval: 180_000,
  })
}

export function useMatchDetail(id: string) {
  const initialized = useAuthStore((s) => s.initialized)
  const userId = useAuthStore((s) => s.user?.id ?? 'anon')
  const hasToken = useAuthStore((s) => Boolean(s.token || s.session?.access_token))
  return useQuery({
    queryKey: ['match', id, userId, hasToken],
    queryFn: () => api.getMatch(id),
    enabled: initialized && !!id,
  })
}

export function useMatchLookup(
  params: {
    id?: string
    eventId?: string
    sport?: string
    date?: string
    home?: string
    away?: string
  },
  enabled = true,
) {
  const initialized = useAuthStore((s) => s.initialized)
  const userId = useAuthStore((s) => s.user?.id ?? 'anon')
  const hasToken = useAuthStore((s) => Boolean(s.token || s.session?.access_token))
  const hasKey = Boolean(params.id || params.eventId || (params.home && params.away))
  return useQuery({
    queryKey: [
      'match-lookup',
      params.eventId ?? '',
      params.id ?? '',
      params.sport ?? '',
      params.date ?? '',
      params.home ?? '',
      params.away ?? '',
      userId,
      hasToken,
    ],
    queryFn: () => api.lookupMatch(params),
    enabled: initialized && enabled && hasKey,
    staleTime: 60_000,
    retry: 1,
  })
}

export function useStats(days = 30) {
  return useQuery({
    queryKey: ['stats', days],
    queryFn: () => api.getStats(days),
    staleTime: 300_000,
  })
}

export function useAvailableDates() {
  return useQuery({
    queryKey: ['dates'],
    queryFn: () => api.getAvailableDates(),
    staleTime: 600_000,
  })
}

export function useLiveScores(sport: string = 'all') {
  const initialized = useAuthStore((s) => s.initialized)
  const userId = useAuthStore((s) => s.user?.id ?? 'anon')
  const hasToken = useAuthStore((s) => Boolean(s.token || s.session?.access_token))
  return useQuery({
    queryKey: ['live-scores', sport || 'all', userId, hasToken],
    queryFn: () => api.getLiveScores(sport || 'all'),
    enabled: initialized,
    staleTime: 10_000,            // 10s stale
    refetchInterval: 20_000,      // Poll every 20s
    refetchIntervalInBackground: false,  // Stop when tab is inactive
  })
}

export function useLiveHotMatches(sport: string = 'all', enabled = true) {
  const initialized = useAuthStore((s) => s.initialized)
  const userId = useAuthStore((s) => s.user?.id ?? 'anon')
  const hasToken = useAuthStore((s) => Boolean(s.token || s.session?.access_token))
  return useQuery({
    queryKey: ['live-hot', sport || 'all', userId, hasToken],
    queryFn: () => api.getLiveHotMatches(sport || 'all'),
    enabled: initialized && enabled,
    staleTime: 20_000,
    refetchInterval: enabled ? 45_000 : false,
    refetchIntervalInBackground: false,
    retry: 1,
  })
}

export function useDataHubStatus(enabled = true) {
  return useQuery({
    queryKey: ['data-hub-status'],
    queryFn: () => api.getDataHubStatus(),
    enabled,
    staleTime: 60_000,
    retry: 0,
  })
}

export function useLiveMatchDetail(
  params: {
    eventId?: string | null
    sport: string
    home?: string | null
    away?: string | null
    date?: string | null
    homeScore?: number | null
    awayScore?: number | null
    minute?: string | null
    status?: string | null
    preHome?: number | null
    preDraw?: number | null
    preAway?: number | null
  },
  enabled = true,
) {
  const isLive = params.status === 'live' || params.status === 'halftime'
  return useQuery({
    queryKey: [
      'live-match',
      params.eventId ?? '',
      params.sport,
      params.home ?? '',
      params.away ?? '',
      params.homeScore ?? '',
      params.awayScore ?? '',
      params.minute ?? '',
      params.status ?? '',
    ],
    queryFn: () =>
      api.getLiveMatchDetail({
        eventId: params.eventId || '',
        sport: params.sport,
        home: params.home,
        away: params.away,
        date: params.date,
        homeScore: params.homeScore,
        awayScore: params.awayScore,
        minute: params.minute,
        status: params.status,
        preHome: params.preHome,
        preDraw: params.preDraw,
        preAway: params.preAway,
      }),
    enabled: enabled && Boolean(params.eventId),
    staleTime: 10_000,
    refetchInterval: enabled && isLive ? 20_000 : false,
    refetchIntervalInBackground: false,
    retry: 1,
  })
}

// ---------------------------------------------------------------------------
// User Bets hooks
// ---------------------------------------------------------------------------

export function useBets(params?: { status?: string; days?: number; limit?: number }) {
  const signedIn = useAuthStore((s) => !!s.user)
  return useQuery({
    enabled: signedIn,
    queryKey: ['bets', params?.status, params?.days, params?.limit],
    queryFn: () => api.getBets(params),
    staleTime: 30_000,
  })
}

export function useBetStats() {
  const signedIn = useAuthStore((s) => !!s.user)
  return useQuery({
    enabled: signedIn,
    queryKey: ['bet-stats'],
    queryFn: () => api.getBetStats(),
    staleTime: 60_000,
  })
}

export function useCreateBet() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: api.createBet,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['bets'] })
      qc.invalidateQueries({ queryKey: ['bet-stats'] })
    },
  })
}

export function useSettleBet() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({
      betId,
      ...data
    }: {
      betId: number
      actual_result?: string
      home_score?: number
      away_score?: number
      status?: 'won' | 'lost' | 'void'
    }) => api.settleBet(betId, data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['bets'] })
      qc.invalidateQueries({ queryKey: ['bet-stats'] })
    },
  })
}

export function useAutoSettleBets() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => api.autoSettleBets(),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['bets'] })
      qc.invalidateQueries({ queryKey: ['bet-stats'] })
    },
  })
}

export function useDeleteBet() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: api.deleteBet,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['bets'] })
      qc.invalidateQueries({ queryKey: ['bet-stats'] })
    },
  })
}

// ---------------------------------------------------------------------------
// Weather
// ---------------------------------------------------------------------------

export function useWeather(city: string, date?: string) {
  return useQuery({
    queryKey: ['weather', city, date],
    queryFn: () => api.getWeather(city, date),
    enabled: !!city,
    staleTime: 3600_000,       // 1 hour
    retry: false,              // Don't retry unknown club/city names
  })
}

// ---------------------------------------------------------------------------
// League Standings (Football-Data.org)
// ---------------------------------------------------------------------------

export function useStandings(league: string = 'PL') {
  return useQuery({
    queryKey: ['standings', league],
    queryFn: () => api.getStandings(league),
    staleTime: 600_000,   // 10 min
    retry: 1,
  })
}

export function useAvailableLeagues() {
  return useQuery({
    queryKey: ['available-leagues'],
    queryFn: () => api.getAvailableLeagues(),
    staleTime: 3600_000,
  })
}

// ---------------------------------------------------------------------------
// Separate League & Cup Standings Tables
// ---------------------------------------------------------------------------

export function useStandingsCatalog(params?: { date?: string; sport?: string; category?: 'league' | 'cup' }) {
  return useQuery({
    queryKey: ['standings-catalog', params?.date ?? 'latest', params?.sport ?? 'all', params?.category ?? 'all'],
    queryFn: () => api.getStandingsCatalog(params),
    staleTime: 300_000,
    retry: 1,
  })
}

export function useCompetitionTable(
  params: { tableId: string; date?: string; home?: string; away?: string },
  enabled = true,
) {
  return useQuery({
    queryKey: ['competition-table', params.tableId, params.date ?? 'latest', params.home ?? '', params.away ?? ''],
    queryFn: () => api.getCompetitionTable(params),
    enabled: enabled && Boolean(params.tableId),
    staleTime: 300_000,
    retry: 1,
  })
}

export function useMatchStandings(
  params: {
    sport: string
    home?: string
    away?: string
    date?: string
    eventId?: string | null
    league?: string | null
    country?: string | null
    tableId?: string | null
    competitionType?: string | null
    homeLeagueTableId?: string | null
    awayLeagueTableId?: string | null
  },
  enabled = true,
) {
  return useQuery({
    queryKey: [
      'match-standings',
      params.sport,
      params.date ?? '',
      params.eventId ?? '',
      params.tableId ?? '',
      params.homeLeagueTableId ?? '',
      params.awayLeagueTableId ?? '',
      params.league ?? '',
      params.home ?? '',
      params.away ?? '',
    ],
    queryFn: () => api.getMatchStandings(params),
    enabled: enabled && Boolean(params.sport),
    staleTime: 300_000,
    retry: 1,
  })
}

// ---------------------------------------------------------------------------
// Team info (TheSportsDB)
// ---------------------------------------------------------------------------

export function useTeamInfo(team: string) {
  return useQuery({
    queryKey: ['team-info', team],
    queryFn: () => api.getTeamInfo(team),
    enabled: !!team,
    staleTime: 86400_000,   // 24h — metadata rarely changes
    retry: 1,
  })
}
