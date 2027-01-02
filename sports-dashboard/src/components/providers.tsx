// ============================================================================
// React‑Query + Theme Provider wrapper (client component)
// ============================================================================
'use client'

import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { ThemeProvider as NextThemesProvider } from 'next-themes'
import { useEffect, useState, type ReactNode } from 'react'
import { installClientGuards } from '@/lib/domGuard'
import { useLanguageStore } from '@/store/languageStore'

if (typeof window !== 'undefined') {
  installClientGuards()
}

export function Providers({ children }: { children: ReactNode }) {
  useEffect(() => {
    installClientGuards()
    useLanguageStore.getState().init()
  }, [])

  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: { retry: 2, refetchOnWindowFocus: false },
        },
      }),
  )

  return (
    <QueryClientProvider client={queryClient}>
      <NextThemesProvider
        attribute="class"
        /* Dark is the designed default; the toggle still lets users opt out. */
        defaultTheme="dark"
        enableSystem={false}
        disableTransitionOnChange
      >
        {children}
      </NextThemesProvider>
    </QueryClientProvider>
  )
}
