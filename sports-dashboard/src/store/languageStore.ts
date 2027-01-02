// ============================================================================
// Lightweight PL / EN language preference store (SSR-safe for English SEO)
// ============================================================================
'use client'

import { create } from 'zustand'

export type AppLang = 'en' | 'pl'

const STORAGE_KEY = 'pickly-lang'

interface LanguageState {
  lang: AppLang
  initialized: boolean
  init: () => void
  setLang: (lang: AppLang) => void
  toggleLang: () => void
}

export const useLanguageStore = create<LanguageState>((set, get) => ({
  // Default to English on server/static build so Googlebot indexes clean EN SEO pages.
  lang: 'en',
  initialized: false,

  init: () => {
    if (get().initialized || typeof window === 'undefined') return
    let next: AppLang = 'en'
    try {
      const saved = window.localStorage.getItem(STORAGE_KEY)
      if (saved === 'pl' || saved === 'en') {
        next = saved
      } else {
        const navLang = (window.navigator.language || '').toLowerCase()
        if (navLang.startsWith('pl')) next = 'pl'
      }
    } catch {
      next = 'en'
    }
    set({ lang: next, initialized: true })
  },

  setLang: (lang) => {
    set({ lang, initialized: true })
    if (typeof window !== 'undefined') {
      try {
        window.localStorage.setItem(STORAGE_KEY, lang)
      } catch {
        // ignore storage errors
      }
    }
  },

  toggleLang: () => {
    const next: AppLang = get().lang === 'pl' ? 'en' : 'pl'
    get().setLang(next)
  },
}))

export function useLang() {
  const lang = useLanguageStore((s) => s.lang)
  const setLang = useLanguageStore((s) => s.setLang)
  const toggleLang = useLanguageStore((s) => s.toggleLang)
  return {
    lang,
    isPl: lang === 'pl',
    setLang,
    toggleLang,
    t: (pl: string, en: string) => (lang === 'pl' ? pl : en),
  }
}
