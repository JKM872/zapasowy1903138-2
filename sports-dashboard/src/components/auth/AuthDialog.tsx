// ============================================================================
// AuthDialog — login / register modal (Firebase Auth + Google)
// ============================================================================
'use client'

import { useEffect, useState } from 'react'
import Link from 'next/link'
import { toast } from 'sonner'
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription,
} from '@/components/ui/dialog'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Loader2 } from 'lucide-react'
import { PicklyLogo } from '@/components/shared/PicklyLogo'
import { useAuthStore } from '@/store/authStore'

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/
const GOOGLE_CLIENT_ID = process.env.NEXT_PUBLIC_GOOGLE_CLIENT_ID ?? ''

function isMobileOrTouch(): boolean {
  if (typeof window === 'undefined') return false
  const ua = navigator.userAgent || ''
  const coarse = typeof window.matchMedia === 'function' && window.matchMedia('(pointer: coarse)').matches
  const isIpadDesktop = /Macintosh/i.test(ua) && (navigator.maxTouchPoints || 0) > 1
  return (
    coarse ||
    isIpadDesktop ||
    window.innerWidth < 768 ||
    /Android|iPhone|iPad|iPod|Mobile|CriOS|FxiOS|EdgiOS|SamsungBrowser/i.test(ua)
  )
}

function isInAppBrowser(): boolean {
  if (typeof navigator === 'undefined') return false
  return /FBAN|FBAV|Instagram|Line\/|MicroMessenger|BytedanceWebview|TikTok|Snapchat|LinkedInApp/i.test(
    navigator.userAgent || '',
  )
}

interface GoogleIdConfiguration {
  client_id: string
  nonce?: string
  ux_mode?: 'popup' | 'redirect'
  context?: 'signin' | 'signup' | 'use'
  callback: (response: { credential?: string }) => void
}

interface GoogleButtonOptions {
  theme?: 'outline' | 'filled_blue' | 'filled_black'
  size?: 'large' | 'medium' | 'small'
  shape?: 'rectangular' | 'pill' | 'circle' | 'square'
  text?: 'signin_with' | 'signup_with' | 'continue_with' | 'signin'
  logo_alignment?: 'left' | 'center'
  width?: number
}

declare global {
  interface Window {
    google?: {
      accounts?: {
        id?: {
          initialize: (config: GoogleIdConfiguration) => void
          renderButton: (parent: HTMLElement, options: GoogleButtonOptions) => void
        }
      }
    }
  }
}

async function generateNoncePair(): Promise<{ raw: string; hashed: string }> {
  const bytes = new Uint8Array(32)
  crypto.getRandomValues(bytes)
  const raw = Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('')
  const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(raw))
  const hashed = Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, '0')).join('')
  return { raw, hashed }
}

function GoogleLogo() {
  return (
    <svg width="18" height="18" viewBox="0 0 48 48" aria-hidden="true" focusable="false">
      <path fill="#FFC107" d="M43.6 20.5H42V20H24v8h11.3C33.7 32.7 29.2 36 24 36c-6.6 0-12-5.4-12-12s5.4-12 12-12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 12.9 4 4 12.9 4 24s8.9 20 20 20 20-8.9 20-20c0-1.3-.1-2.4-.4-3.5z" />
      <path fill="#FF3D00" d="M6.3 14.7l6.6 4.8C14.7 15.1 19 12 24 12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 16.3 4 9.7 8.3 6.3 14.7z" />
      <path fill="#4CAF50" d="M24 44c5.2 0 9.9-2 13.4-5.2l-6.2-5.2C29.2 35.1 26.7 36 24 36c-5.2 0-9.6-3.3-11.3-8l-6.5 5C9.5 39.6 16.2 44 24 44z" />
      <path fill="#1976D2" d="M43.6 20.5H42V20H24v8h11.3c-.8 2.2-2.2 4.2-4.1 5.6l6.2 5.2C37 39.2 44 34 44 24c0-1.3-.1-2.4-.4-3.5z" />
    </svg>
  )
}

interface Props {
  open: boolean
  onOpenChange: (open: boolean) => void
}

export function AuthDialog({ open, onOpenChange }: Props) {
  const [mode, setMode] = useState<'login' | 'register'>('login')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [success, setSuccess] = useState<string | null>(null)
  const [gsiReady, setGsiReady] = useState(false)
  const [gsiFailed, setGsiFailed] = useState(false)
  const [scriptLoaded, setScriptLoaded] = useState(false)
  const [googleBtnContainer, setGoogleBtnContainer] = useState<HTMLDivElement | null>(null)
  const [useRedirectOnly, setUseRedirectOnly] = useState(true)
  const [inAppBrowser, setInAppBrowser] = useState(false)
  const [googleRedirecting, setGoogleRedirecting] = useState(false)
  const { signIn, signUp, signInWithGoogle, signInWithGoogleIdToken, loading } = useAuthStore()

  useEffect(() => {
    setUseRedirectOnly(isMobileOrTouch())
    setInAppBrowser(isInAppBrowser())
    const onPageShow = () => {
      setGoogleRedirecting(false)
    }
    window.addEventListener('pageshow', onPageShow)
    return () => window.removeEventListener('pageshow', onPageShow)
  }, [open])

  useEffect(() => {
    if (!open || !GOOGLE_CLIENT_ID || useRedirectOnly) return
    if (window.google?.accounts?.id) {
      setScriptLoaded(true)
      return
    }
    const existing = document.getElementById('google-gsi-client') as HTMLScriptElement | null
    if (existing) {
      const onLoad = () => setScriptLoaded(true)
      const onError = () => setGsiFailed(true)
      existing.addEventListener('load', onLoad)
      existing.addEventListener('error', onError)
      return () => {
        existing.removeEventListener('load', onLoad)
        existing.removeEventListener('error', onError)
      }
    }
    const script = document.createElement('script')
    script.id = 'google-gsi-client'
    script.src = 'https://accounts.google.com/gsi/client'
    script.async = true
    script.defer = true
    script.onload = () => setScriptLoaded(true)
    script.onerror = () => setGsiFailed(true)
    document.head.appendChild(script)
  }, [open, useRedirectOnly])

  useEffect(() => {
    if (!open || !GOOGLE_CLIENT_ID || useRedirectOnly || gsiFailed || !scriptLoaded || !googleBtnContainer) return
    const gsi = window.google?.accounts?.id
    if (!gsi) return
    let cancelled = false

    generateNoncePair()
      .then(({ raw, hashed }) => {
        if (cancelled || !googleBtnContainer) return
        googleBtnContainer.innerHTML = ''
        gsi.initialize({
          client_id: GOOGLE_CLIENT_ID,
          nonce: hashed,
          ux_mode: 'popup',
          context: mode === 'register' ? 'signup' : 'signin',
          callback: async (resp) => {
            if (!resp?.credential) {
              setError('Google sign-in did not return a credential. Please try again.')
              return
            }
            setError(null)
            setSuccess(null)
            const { error: err } = await signInWithGoogleIdToken(resp.credential, raw)
            if (err) {
              setError(err)
            } else {
              onOpenChange(false)
            }
          },
        })
        const parentW = googleBtnContainer.parentElement?.clientWidth || googleBtnContainer.clientWidth || 320
        const width = Math.max(260, Math.min(336, parentW))
        gsi.renderButton(googleBtnContainer, {
          theme: 'outline',
          size: 'large',
          shape: 'rectangular',
          text: mode === 'register' ? 'signup_with' : 'continue_with',
          logo_alignment: 'center',
          width,
        })
        setGsiReady(true)
      })
      .catch(() => {
        if (!cancelled) setGsiFailed(true)
      })

    return () => {
      cancelled = true
    }
  }, [open, mode, useRedirectOnly, scriptLoaded, gsiFailed, googleBtnContainer, signInWithGoogleIdToken, onOpenChange])

  const handleOpenChange = (next: boolean) => {
    if (!next) {
      setError(null)
      setSuccess(null)
      setGoogleRedirecting(false)
    }
    onOpenChange(next)
  }

  const handleGoogle = async () => {
    setError(null)
    setSuccess(null)
    setGoogleRedirecting(true)
    const { error: err, canceled, redirecting } = await signInWithGoogle()
    if (err) {
      setGoogleRedirecting(false)
      setError(err)
    } else if (canceled) {
      setGoogleRedirecting(false)
    } else if (!redirecting) {
      setGoogleRedirecting(false)
      handleOpenChange(false)
    }
  }

  const handleSubmit = async () => {
    setError(null)
    setSuccess(null)
    if (!email || !password) {
      setError('Enter your email and password')
      return
    }
    if (!EMAIL_RE.test(email.trim())) {
      setError('Enter a valid email address (e.g. you@example.com)')
      return
    }
    if (password.length < 6) {
      setError('Password must be at least 6 characters')
      return
    }

    if (mode === 'login') {
      const { error: err } = await signIn(email.trim(), password)
      if (err) setError(err)
      else handleOpenChange(false)
    } else {
      const { error: err, immediateSignIn } = await signUp(email.trim(), password)
      if (err) {
        setError(err)
      } else if (immediateSignIn) {
        toast.success(`Account created. Signed in as ${email.trim()}`)
        handleOpenChange(false)
      } else {
        setSuccess(`Account created. Check your inbox (${email.trim()}) to confirm your email, then sign in.`)
      }
    }
  }

  return (
    <Dialog open={open} onOpenChange={handleOpenChange}>
      <DialogContent className="max-w-sm">
        <DialogHeader className="space-y-2">
          <PicklyLogo />
          <DialogTitle>{mode === 'login' ? 'Sign in to PicklyPro' : 'Create your account'}</DialogTitle>
          <DialogDescription className="text-xs">
            {mode === 'login'
              ? 'Save picks, sync preferences, and unlock Grade A analysis.'
              : 'Free account for Grade B picks, saved bets, and Pro upgrades.'}
          </DialogDescription>
        </DialogHeader>

        <div className="grid gap-4 py-2">
          {inAppBrowser && (
            <div className="rounded-lg border border-amber-400/40 bg-amber-400/10 p-2.5 text-[11px] leading-relaxed text-amber-200">
              In-app browsers (Instagram, Facebook, TikTok, Messenger) often block Google Sign-In. Open{' '}
              <strong className="text-foreground">picklypro.com</strong> in Safari or Chrome, or sign in with email &amp; password below.
            </div>
          )}

          {!useRedirectOnly && GOOGLE_CLIENT_ID && !gsiFailed && (
            <div className="space-y-1.5">
              <div
                ref={setGoogleBtnContainer}
                className="flex min-h-[44px] w-full justify-center"
              />
              {gsiReady && (
                <button
                  type="button"
                  onClick={handleGoogle}
                  disabled={loading || googleRedirecting}
                  className="mx-auto block text-[11px] text-muted-foreground underline underline-offset-2 hover:text-foreground disabled:opacity-50"
                >
                  {googleRedirecting ? 'Redirecting to Google...' : 'Popup blocked? Sign in with redirect'}
                </button>
              )}
            </div>
          )}

          {(useRedirectOnly || !gsiReady || gsiFailed || !GOOGLE_CLIENT_ID) && (
            <Button
              type="button"
              variant="outline"
              onClick={handleGoogle}
              disabled={loading || googleRedirecting}
              className="h-11 w-full font-semibold"
              aria-label={mode === 'login' ? 'Sign in with Google' : 'Sign up with Google'}
            >
              {googleRedirecting ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <GoogleLogo />
              )}
              <span className="ml-2">
                {googleRedirecting ? 'Redirecting to Google...' : 'Continue with Google'}
              </span>
            </Button>
          )}

          <div className="flex items-center gap-2 text-xs text-muted-foreground" aria-hidden="true">
            <span className="h-px flex-1 bg-border" />
            or
            <span className="h-px flex-1 bg-border" />
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="auth-email">Email</Label>
            <Input
              id="auth-email"
              type="email"
              inputMode="email"
              autoComplete="email"
              required
              aria-invalid={!!error}
              placeholder="you@example.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && handleSubmit()}
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="auth-password">Password</Label>
            <Input
              id="auth-password"
              type="password"
              autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
              placeholder="••••••••"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && handleSubmit()}
            />
          </div>

          {error && <p role="alert" className="text-xs text-destructive">{error}</p>}
          {success && <p role="status" className="text-xs text-emerald-600">{success}</p>}

          <Button onClick={handleSubmit} disabled={loading} className="w-full">
            {loading && <Loader2 className="h-4 w-4 animate-spin mr-2" />}
            {mode === 'login' ? 'Sign in' : 'Sign up'}
          </Button>

          <p className="text-[11px] text-center text-muted-foreground leading-relaxed">
            By continuing, you automatically accept our{' '}
            <Link href="/terms" className="underline hover:text-foreground">Terms</Link> and{' '}
            <Link href="/privacy" className="underline hover:text-foreground">Privacy Policy</Link>.
          </p>

          <p className="text-xs text-center text-muted-foreground">
            {mode === 'login' ? (
              <>
                Don’t have an account?{' '}
                <button className="text-primary underline" onClick={() => { setMode('register'); setError(null); setSuccess(null) }}>
                  Sign up
                </button>
              </>
            ) : (
              <>
                Already have an account?{' '}
                <button className="text-primary underline" onClick={() => { setMode('login'); setError(null); setSuccess(null) }}>
                  Sign in
                </button>
              </>
            )}
          </p>
        </div>
      </DialogContent>
    </Dialog>
  )
}
