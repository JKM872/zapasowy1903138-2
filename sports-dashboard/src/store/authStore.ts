// ============================================================================
// Auth Store — Zustand store (Firebase Auth primary, Supabase fallback)
// ============================================================================
'use client'

import { create } from 'zustand'
import {
  createUserWithEmailAndPassword,
  getRedirectResult,
  onIdTokenChanged,
  sendEmailVerification,
  signInWithEmailAndPassword,
  signInWithPopup,
  signInWithRedirect,
  signOut as fbSignOut,
  type User as FirebaseUser,
} from 'firebase/auth'
import { firebaseAuth, googleProvider } from '@/lib/firebase'
import { supabase } from '@/lib/supabase'
import type { Session, User as SupabaseUser } from '@supabase/supabase-js'

export interface AuthUser {
  id: string
  email: string | null
  displayName?: string | null
  photoURL?: string | null
  emailVerified?: boolean
  provider: 'firebase' | 'supabase'
}

const POST_AUTH_RETURN_KEY = 'pickly_post_auth_return'

function isSafeRelativePath(path: string): boolean {
  return path.startsWith('/') && !path.startsWith('//')
}

function consumePostAuthReturn(): string | null {
  try {
    const saved = window.sessionStorage.getItem(POST_AUTH_RETURN_KEY)
    if (!saved) return null
    window.sessionStorage.removeItem(POST_AUTH_RETURN_KEY)
    return isSafeRelativePath(saved) ? saved : null
  } catch {
    return null
  }
}

interface AuthResult {
  error: string | null
  /** True when registration immediately established an authenticated session */
  immediateSignIn?: boolean
  /** True when user closed the OAuth popup intentionally (not an error) */
  canceled?: boolean
  /** True when full-page OAuth redirect is in progress */
  redirecting?: boolean
}

interface AuthState {
  user: AuthUser | null
  token: string
  session: Session | null
  loading: boolean
  initialized: boolean
  authProvider: 'firebase' | 'supabase' | 'none'

  init: () => Promise<void>
  signIn: (email: string, password: string) => Promise<AuthResult>
  signUp: (email: string, password: string) => Promise<AuthResult>
  signInWithGoogle: () => Promise<AuthResult>
  signInWithGoogleIdToken: (credential: string, nonce: string) => Promise<AuthResult>
  signOut: () => Promise<void>

  /** Convenience: returns Bearer token or empty string */
  getToken: () => string
}

function mapFirebaseUser(u: FirebaseUser): AuthUser {
  return {
    id: u.uid,
    email: u.email ?? null,
    displayName: u.displayName ?? null,
    photoURL: u.photoURL ?? null,
    emailVerified: u.emailVerified,
    provider: 'firebase',
  }
}

function mapSupabaseUser(u: SupabaseUser): AuthUser {
  const meta = (u.user_metadata ?? {}) as Record<string, unknown>
  const displayName =
    (typeof meta.full_name === 'string' && meta.full_name) ||
    (typeof meta.name === 'string' && meta.name) ||
    null
  const photoURL =
    (typeof meta.avatar_url === 'string' && meta.avatar_url) ||
    (typeof meta.picture === 'string' && meta.picture) ||
    null
  return {
    id: u.id,
    email: u.email ?? null,
    displayName,
    photoURL,
    emailVerified: Boolean(u.email_confirmed_at),
    provider: 'supabase',
  }
}

/** Map Firebase Auth error codes to concise user-friendly messages */
export function friendlyFirebaseError(err: unknown): { message: string; canceled?: boolean } {
  const code = (err as { code?: string } | null)?.code ?? ''
  switch (code) {
    case 'auth/invalid-credential':
    case 'auth/wrong-password':
    case 'auth/user-not-found':
      return { message: 'Invalid email or password.' }
    case 'auth/invalid-email':
      return { message: 'Enter a valid email address.' }
    case 'auth/email-already-in-use':
      return { message: 'An account with this email already exists. Try signing in.' }
    case 'auth/weak-password':
      return { message: 'Password must be at least 6 characters.' }
    case 'auth/too-many-requests':
      return { message: 'Too many attempts. Please wait a moment and try again.' }
    case 'auth/popup-closed-by-user':
    case 'auth/cancelled-popup-request':
      return { message: '', canceled: true }
    case 'auth/unauthorized-domain':
      return { message: 'This domain is not authorized in Firebase Auth yet. Please try email & password or check Firebase authorized domains.' }
    case 'auth/operation-not-allowed':
      return { message: 'This sign-in method is not enabled yet in Firebase Authentication.' }
    case 'auth/network-request-failed':
      return { message: 'Network error. Please check your connection and try again.' }
    default: {
      const msg = err instanceof Error ? err.message : ''
      return { message: msg || 'Authentication failed. Please try again.' }
    }
  }
}

/** Map raw Supabase OAuth errors to a friendly English message */
export function friendlyOAuthError(raw?: string | null): string {
  const msg = (raw ?? '').toLowerCase()
  if (msg.includes('provider is not enabled') || msg.includes('unsupported provider')) {
    return 'Google sign-in is not enabled yet. Please use email and password for now.'
  }
  return 'Google sign-in failed. Please try again or use email and password.'
}

export const useAuthStore = create<AuthState>((set, get) => ({
  user: null,
  token: '',
  session: null,
  loading: true,
  initialized: false,
  authProvider: firebaseAuth ? 'firebase' : supabase ? 'supabase' : 'none',

  init: async () => {
    if (get().initialized) return

    // Primary: Firebase Authentication
    if (firebaseAuth) {
      set({ initialized: true, authProvider: 'firebase' })

      // Complete any pending mobile redirect sign-in silently
      getRedirectResult(firebaseAuth).catch(() => {})

      onIdTokenChanged(firebaseAuth, async (fbUser) => {
        if (!fbUser) {
          set({ user: null, token: '', session: null, loading: false })
          return
        }
        try {
          const idToken = await fbUser.getIdToken()
          set({
            user: mapFirebaseUser(fbUser),
            token: idToken,
            session: null,
            loading: false,
          })
        } catch {
          set({
            user: mapFirebaseUser(fbUser),
            token: '',
            session: null,
            loading: false,
          })
        }
      })
      return
    }

    // Fallback: Supabase Auth
    if (!supabase) {
      set({ loading: false, initialized: true, authProvider: 'none' })
      return
    }

    // Register auth listener BEFORE getSession() so no SIGNED_IN event during PKCE code exchange is missed.
    supabase.auth.onAuthStateChange((_event, session) => {
      const u = session?.user
      set({
        user: u ? mapSupabaseUser(u) : null,
        token: session?.access_token ?? '',
        session,
        loading: false,
        initialized: true,
        authProvider: 'supabase',
      })
      if (u && typeof window !== 'undefined') {
        const saved = consumePostAuthReturn()
        const current = `${window.location.pathname}${window.location.search}`
        if (saved && saved !== current) {
          window.location.replace(saved)
        }
      }
    })

    // Reset loading flag if mobile Safari/Chrome restores page from bfcache after Back button.
    if (typeof window !== 'undefined') {
      window.addEventListener('pageshow', (ev) => {
        if (ev.persisted) {
          set({ loading: false })
        }
      })
    }

    try {
      const { data } = await supabase.auth.getSession()
      const supaUser = data.session?.user
      set({
        user: supaUser ? mapSupabaseUser(supaUser) : null,
        token: data.session?.access_token ?? '',
        session: data.session ?? null,
        loading: false,
        initialized: true,
        authProvider: 'supabase',
      })
      if (supaUser && typeof window !== 'undefined') {
        const saved = consumePostAuthReturn()
        const current = `${window.location.pathname}${window.location.search}`
        if (saved && saved !== current) {
          window.location.replace(saved)
        }
      } else if (typeof window !== 'undefined') {
        const params = new URLSearchParams(window.location.search)
        if (params.has('error') || params.has('error_description')) {
          console.warn('OAuth redirect error:', params.get('error_description') || params.get('error'))
          params.delete('error')
          params.delete('error_description')
          params.delete('error_code')
          const cleanQs = params.toString()
          window.history.replaceState({}, '', `${window.location.pathname}${cleanQs ? `?${cleanQs}` : ''}${window.location.hash}`)
        }
      }
    } catch {
      set({
        user: null,
        token: '',
        session: null,
        loading: false,
        initialized: true,
        authProvider: 'supabase',
      })
    }
  },

  signIn: async (email, password) => {
    if (firebaseAuth) {
      set({ loading: true })
      try {
        const cred = await signInWithEmailAndPassword(firebaseAuth, email, password)
        const idToken = await cred.user.getIdToken()
        set({
          user: mapFirebaseUser(cred.user),
          token: idToken,
          loading: false,
        })
        return { error: null }
      } catch (err) {
        set({ loading: false })
        return { error: friendlyFirebaseError(err).message }
      }
    }

    if (!supabase) return { error: 'Authentication is not configured' }
    set({ loading: true })
    const { data, error } = await supabase.auth.signInWithPassword({ email, password })
    if (data.session?.user) {
      set({
        user: mapSupabaseUser(data.session.user),
        token: data.session.access_token ?? '',
        session: data.session,
        loading: false,
      })
    } else {
      set({ loading: false })
    }
    return { error: error?.message ?? null }
  },

  signUp: async (email, password) => {
    if (firebaseAuth) {
      set({ loading: true })
      try {
        const cred = await createUserWithEmailAndPassword(firebaseAuth, email, password)
        const idToken = await cred.user.getIdToken()
        // Send verification email in the background without blocking sign-in
        sendEmailVerification(cred.user).catch(() => {})
        set({
          user: mapFirebaseUser(cred.user),
          token: idToken,
          loading: false,
        })
        return { error: null, immediateSignIn: true }
      } catch (err) {
        set({ loading: false })
        return { error: friendlyFirebaseError(err).message }
      }
    }

    if (!supabase) return { error: 'Authentication is not configured' }
    set({ loading: true })
    const { data, error } = await supabase.auth.signUp({
      email,
      password,
      options: { emailRedirectTo: window.location.origin },
    })
    if (data.session?.user) {
      set({
        user: mapSupabaseUser(data.session.user),
        token: data.session.access_token ?? '',
        session: data.session,
        loading: false,
      })
    } else {
      set({ loading: false })
    }
    return { error: error?.message ?? null, immediateSignIn: Boolean(data.session) }
  },

  signInWithGoogle: async () => {
    if (firebaseAuth) {
      set({ loading: true })
      try {
        const cred = await signInWithPopup(firebaseAuth, googleProvider)
        const idToken = await cred.user.getIdToken()
        set({
          user: mapFirebaseUser(cred.user),
          token: idToken,
          loading: false,
        })
        return { error: null }
      } catch (err) {
        const code = (err as { code?: string } | null)?.code ?? ''
        // Fallback to redirect flow if the browser blocks popups
        if (code === 'auth/popup-blocked') {
          try {
            await signInWithRedirect(firebaseAuth, googleProvider)
            return { error: null }
          } catch (redirErr) {
            set({ loading: false })
            return { error: friendlyFirebaseError(redirErr).message }
          }
        }
        set({ loading: false })
        const mapped = friendlyFirebaseError(err)
        if (mapped.canceled) return { error: null, canceled: true }
        return { error: mapped.message }
      }
    }

    if (!supabase) return { error: 'Sign-in is not available right now. Please try again later.' }
    set({ loading: true })
    if (typeof window !== 'undefined') {
      const params = new URLSearchParams(window.location.search)
      const hasOAuthParams = params.has('code') || params.has('error') || params.has('error_description')
      if (window.location.search && !hasOAuthParams) {
        const returnTo = `${window.location.pathname}${window.location.search}`
        if (isSafeRelativePath(returnTo)) {
          try {
            window.sessionStorage.setItem(POST_AUTH_RETURN_KEY, returnTo)
          } catch {
            // ignore storage errors
          }
        }
      }
    }
    const redirectTo = `${window.location.origin}${window.location.pathname}`
    const { data, error } = await supabase.auth.signInWithOAuth({
      provider: 'google',
      options: {
        redirectTo,
        queryParams: { prompt: 'select_account' },
      },
    })
    if (error || !data?.url) {
      set({ loading: false })
      return { error: friendlyOAuthError(error?.message) }
    }
    return { error: null, redirecting: true }
  },

  signInWithGoogleIdToken: async (credential: string, nonce: string) => {
    if (!supabase) return { error: 'Sign-in is not available right now. Please try again later.' }
    set({ loading: true })
    const { data, error } = await supabase.auth.signInWithIdToken({
      provider: 'google',
      token: credential,
      nonce,
    })
    if (data.session?.user) {
      set({
        user: mapSupabaseUser(data.session.user),
        token: data.session.access_token ?? '',
        session: data.session,
        loading: false,
      })
    } else {
      set({ loading: false })
    }
    return { error: error ? friendlyOAuthError(error.message) : null }
  },

  signOut: async () => {
    if (firebaseAuth) {
      await fbSignOut(firebaseAuth)
      set({ user: null, token: '', session: null })
      return
    }
    if (!supabase) return
    await supabase.auth.signOut()
    set({ user: null, token: '', session: null })
  },

  getToken: () => {
    const { token, session } = get()
    const raw = token || session?.access_token || ''
    return raw ? `Bearer ${raw}` : ''
  },
}))
