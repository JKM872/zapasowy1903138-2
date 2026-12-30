// ============================================================================
// useSubscription – current user's subscription status (Grade A access)
// ============================================================================
'use client'

import { useQuery } from '@tanstack/react-query'
import * as api from '@/lib/api'
import { useAuthStore } from '@/store/authStore'

/**
 * Returns the current user's subscription status.
 * Only queries when the user is authenticated; anonymous users are inactive.
 */
export function useSubscription() {
  const user = useAuthStore((s) => s.user)
  const hasToken = useAuthStore((s) => Boolean(s.token || s.session?.access_token))

  const query = useQuery({
    queryKey: ['subscription', user?.id ?? 'anon', hasToken],
    queryFn: () => api.getSubscriptionStatus(),
    enabled: Boolean(user && hasToken),
    staleTime: 60_000,     // avoid refetching on every render
    retry: 1,
  })

  return {
    ...query,
    isSubscriber: Boolean(user && hasToken && (query.data?.active ?? false)),
    isVip: Boolean(user && hasToken && (query.data?.isVip ?? false)),
    isOwner: Boolean(user && hasToken && (query.data?.isOwner ?? false)),
    mcpAccess: Boolean(user && hasToken && (query.data?.mcpAccess ?? false)),
    plan: query.data?.plan ?? 'free',
    status: query.data?.status ?? 'inactive',
    currentPeriodEnd: query.data?.current_period_end ?? null,
  }
}
