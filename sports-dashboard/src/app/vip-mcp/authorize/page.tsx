'use client'

import { Suspense, useState } from 'react'
import Link from 'next/link'
import { useSearchParams } from 'next/navigation'
import { Bot, Crown, Loader2, Lock, ShieldCheck } from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { AuthDialog } from '@/components/auth/AuthDialog'
import { useAuthStore } from '@/store/authStore'
import { useSubscription } from '@/hooks/useSubscription'
import * as api from '@/lib/api'

function AuthorizeInner() {
  const searchParams = useSearchParams()
  const user = useAuthStore((s) => s.user)
  const { mcpAccess, isVip, isOwner, isLoading } = useSubscription()
  const [authOpen, setAuthOpen] = useState(false)
  const [approving, setApproving] = useState(false)

  const clientId = searchParams.get('client_id') || ''
  const redirectUri = searchParams.get('redirect_uri') || ''
  const codeChallenge = searchParams.get('code_challenge') || ''
  const codeChallengeMethod = searchParams.get('code_challenge_method') || 'S256'
  const state = searchParams.get('state') || ''
  const scope = searchParams.get('scope') || 'vip:read'

  const validRequest = Boolean(clientId && redirectUri && codeChallenge)
  const hasVip = Boolean(mcpAccess || isVip || isOwner)

  const handleApprove = async () => {
    setApproving(true)
    try {
      const res = await api.approveVipOAuth({
        client_id: clientId,
        redirect_uri: redirectUri,
        code_challenge: codeChallenge,
        code_challenge_method: codeChallengeMethod,
        state,
        scope,
      })
      if (res.redirectUrl) {
        window.location.href = res.redirectUrl
      }
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Authorization failed')
      setApproving(false)
    }
  }

  return (
    <div className="mx-auto max-w-lg px-4 py-12">
      <Card className="p-6 space-y-5 border-amber-400/40 bg-card/90">
        <div className="flex items-center gap-3">
          <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-amber-400/15 text-amber-400">
            <Bot className="h-5 w-5" />
          </span>
          <div className="min-w-0">
            <h1 className="text-lg font-extrabold">Authorize PicklyPro VIP MCP</h1>
            <p className="text-xs text-muted-foreground">Connect Gemini, Claude, or ChatGPT to your VIP account</p>
          </div>
        </div>

        {!validRequest ? (
          <div className="rounded-lg border border-destructive/40 bg-destructive/10 p-4 text-xs text-destructive">
            Missing OAuth 2.1 parameters. Start the connection from Gemini, Claude, or ChatGPT using{' '}
            <code className="font-mono break-all">https://picklypro.com/mcp/vip</code>.
          </div>
        ) : !user ? (
          <div className="space-y-3">
            <p className="text-sm text-muted-foreground">
              Sign in with your PicklyPro VIP account to approve this AI connection.
            </p>
            <Button onClick={() => setAuthOpen(true)} className="w-full gap-2">
              <Lock className="h-4 w-4" /> Sign in to PicklyPro
            </Button>
          </div>
        ) : isLoading ? (
          <div className="flex items-center justify-center py-6 text-sm text-muted-foreground gap-2">
            <Loader2 className="h-4 w-4 animate-spin" /> Checking VIP subscription...
          </div>
        ) : !hasVip ? (
          <div className="space-y-4">
            <div className="rounded-lg border border-amber-400/40 bg-amber-400/10 p-4 text-xs text-amber-200 space-y-1">
              <p className="font-bold">VIP Monthly subscription required</p>
              <p>
                Signed in as <span className="font-mono break-all">{user.email}</span>. Remote AI MCP access is exclusive to
                PicklyPro VIP Monthly ($39.99/mo).
              </p>
            </div>
            <Button asChild className="w-full gap-2 bg-gradient-to-r from-amber-400 via-amber-300 to-yellow-400 font-bold text-slate-950 hover:brightness-105">
              <Link href="/pricing">
                <Crown className="h-4 w-4" /> Upgrade to VIP AI Monthly
              </Link>
            </Button>
          </div>
        ) : (
          <div className="space-y-4">
            <div className="rounded-lg border bg-muted/30 p-3.5 text-xs space-y-1.5">
              <p><span className="text-muted-foreground">Account:</span> <strong className="font-mono break-all">{user.email}</strong></p>
              <p><span className="text-muted-foreground">Client:</span> <strong className="font-mono break-all">{clientId}</strong></p>
              <p><span className="text-muted-foreground">Permission:</span> <strong>Read live PicklyPro VIP Grade A picks &amp; analytics ({scope})</strong></p>
            </div>
            <p className="text-[11px] text-muted-foreground">
              This connection stays active only while your VIP Monthly plan is active. You can revoke it anytime at{' '}
              <Link href="/vip-mcp" className="underline text-foreground">/vip-mcp</Link>.
            </p>
            <Button
              onClick={handleApprove}
              disabled={approving}
              className="w-full gap-2 bg-gradient-to-r from-emerald-500 to-teal-400 font-bold text-slate-950 hover:brightness-105"
            >
              {approving ? <Loader2 className="h-4 w-4 animate-spin" /> : <ShieldCheck className="h-4 w-4" />}
              Approve &amp; Connect AI Client
            </Button>
          </div>
        )}
      </Card>
      <AuthDialog open={authOpen} onOpenChange={setAuthOpen} />
    </div>
  )
}

export default function VipMcpAuthorizePage() {
  return (
    <Suspense
      fallback={
        <div className="mx-auto max-w-lg px-4 py-12 text-center text-sm text-muted-foreground">
          Loading authorization...
        </div>
      }
    >
      <AuthorizeInner />
    </Suspense>
  )
}
