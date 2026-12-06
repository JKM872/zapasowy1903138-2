// ============================================================================
// SupportFeedbackDialog – 1-click user bug report, feature request & support
// ============================================================================
'use client'

import { useEffect, useState } from 'react'
import { usePathname } from 'next/navigation'
import { Bug, CreditCard, HelpCircle, LifeBuoy, Lightbulb, Loader2, Mail, Send } from 'lucide-react'
import { toast } from 'sonner'
import {
  Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle,
} from '@/components/ui/dialog'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { cn } from '@/lib/utils'
import { submitFeedback, type FeedbackCategory } from '@/lib/api'
import { useAuthStore } from '@/store/authStore'

const CATEGORIES: { id: FeedbackCategory; label: string; icon: typeof Bug }[] = [
  { id: 'bug', label: 'Report a bug', icon: Bug },
  { id: 'feature', label: 'Feature idea', icon: Lightbulb },
  { id: 'billing', label: 'Billing / Pro', icon: CreditCard },
  { id: 'other', label: 'Other', icon: HelpCircle },
]

export function SupportFeedbackDialog({
  open,
  onOpenChange,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
}) {
  const pathname = usePathname() || '/'
  const user = useAuthStore((s) => s.user)
  const [category, setCategory] = useState<FeedbackCategory>('bug')
  const [email, setEmail] = useState('')
  const [message, setMessage] = useState('')
  const [submitting, setSubmitting] = useState(false)

  useEffect(() => {
    if (open && user?.email && !email) {
      setEmail(user.email)
    }
  }, [open, user?.email, email])

  const trimmed = message.trim()
  const canSubmit = trimmed.length >= 5 && trimmed.length <= 2000 && !submitting

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!canSubmit) return
    setSubmitting(true)
    try {
      await submitFeedback({
        category,
        message: trimmed,
        email: email.trim() || undefined,
        pagePath: pathname,
      })
      toast.success('Thanks! Your message was sent to Pickly Support.')
      setMessage('')
      onOpenChange(false)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Could not send feedback')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-md">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <LifeBuoy className="h-5 w-5 text-emerald-500" />
            Support &amp; Feedback
          </DialogTitle>
          <DialogDescription className="text-xs">
            Spotted an issue, missing pick, or idea to improve Pickly? Send it directly to our team.
          </DialogDescription>
        </DialogHeader>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="space-y-1.5">
            <Label className="text-xs">Topic</Label>
            <div className="grid grid-cols-2 gap-1.5">
              {CATEGORIES.map((cat) => {
                const Icon = cat.icon
                const active = category === cat.id
                return (
                  <button
                    key={cat.id}
                    type="button"
                    onClick={() => setCategory(cat.id)}
                    aria-pressed={active}
                    className={cn(
                      'flex items-center gap-1.5 rounded-md border px-2.5 py-2 text-xs font-medium transition-colors text-left',
                      active
                        ? 'border-emerald-500 bg-emerald-500/15 text-emerald-500'
                        : 'border-border bg-background/60 text-muted-foreground hover:text-foreground',
                    )}
                  >
                    <Icon className="h-3.5 w-3.5 shrink-0" />
                    <span className="truncate">{cat.label}</span>
                  </button>
                )
              })}
            </div>
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="support-email" className="text-xs">
              Reply email <span className="text-muted-foreground">(optional)</span>
            </Label>
            <Input
              id="support-email"
              type="email"
              placeholder="you@example.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </div>

          <div className="space-y-1.5">
            <div className="flex items-center justify-between">
              <Label htmlFor="support-message" className="text-xs">
                Message
              </Label>
              <span className="text-[10px] tabular-nums text-muted-foreground">
                {trimmed.length}/2000
              </span>
            </div>
            <textarea
              id="support-message"
              rows={4}
              maxLength={2000}
              required
              placeholder="Describe what happened, which page you were on, or what you'd like to see..."
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              className="w-full resize-y rounded-md border border-input bg-background p-2.5 text-sm placeholder:text-muted-foreground focus:outline-none focus:ring-1 focus:ring-ring"
            />
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
            <a
              href="mailto:pickly.support@gmail.com"
              className="inline-flex items-center gap-1 text-[11px] text-muted-foreground hover:text-foreground hover:underline"
            >
              <Mail className="h-3 w-3" />
              pickly.support@gmail.com
            </a>
            <Button type="submit" size="sm" disabled={!canSubmit} className="gap-1.5">
              {submitting ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Send className="h-3.5 w-3.5" />}
              Send report
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  )
}

export function SupportButton({ className }: { className?: string }) {
  const [open, setOpen] = useState(false)
  return (
    <>
      <Button
        type="button"
        variant="ghost"
        size="sm"
        onClick={() => setOpen(true)}
        title="Support & Feedback — report a bug or send feedback"
        aria-label="Support & Feedback"
        className={cn('h-8 shrink-0 gap-1.5 px-2 text-xs text-muted-foreground hover:text-foreground', className)}
      >
        <LifeBuoy className="h-4 w-4 text-emerald-500" />
        <span className="hidden md:inline">Support</span>
      </Button>
      <SupportFeedbackDialog open={open} onOpenChange={setOpen} />
    </>
  )
}
