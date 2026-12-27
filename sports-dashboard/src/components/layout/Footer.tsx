import Link from 'next/link'
import { Snowflake } from 'lucide-react'
import { RiskDisclaimer } from '@/components/top/RiskDisclaimer'
import { PicklyLogo } from '@/components/shared/PicklyLogo'
import { FESTIVE_HOLIDAY_ENABLED } from '@/lib/festive'

/**
 * The layout deliberately mirrors a bookmaker, so the footer has to state
 * plainly that this is an analysis tool: no stakes are taken and no payouts are
 * made here.
 */
export function Footer() {
  return (
    <footer className="mt-6 border-t border-border bg-surface-lowest">
      <div className="mx-auto max-w-[1700px] space-y-3 px-2 py-5 text-xs text-muted-foreground sm:px-4">
        <div className="flex flex-wrap items-center justify-between gap-2.5">
          <div className="flex flex-wrap items-center gap-2.5">
            <PicklyLogo />
            {FESTIVE_HOLIDAY_ENABLED && (
              <span className="inline-flex items-center gap-1 rounded border border-gold-solid/50 bg-gold-tint px-2 py-0.5 text-[11px] font-semibold text-on-gold-tint">
                <Snowflake className="h-3 w-3" aria-hidden="true" />
                Happy Holidays 2026
              </span>
            )}
          </div>
          <span className="rounded border border-border bg-panel px-2 py-0.5 font-mono text-[11px] font-semibold text-foreground">
            Analytics only — not a bookmaker. 18+
          </span>
        </div>
        <p className="max-w-3xl leading-relaxed">
          <strong className="text-foreground">PicklyPro</strong> is an analytics
          tool. We are not a bookmaker: we do not accept bets, settle wagers or pay
          out winnings. Odds shown come from third parties and are for information
          only. Probabilities and expected value are model estimates, not a
          guarantee of any result.
        </p>
        <p className="leading-relaxed">
          For users aged 18+ only. Gambling involves the risk of losing money and
          can be addictive. Please gamble responsibly.
        </p>
        <RiskDisclaimer compact className="max-w-3xl" />
        <p className="max-w-3xl leading-relaxed" data-testid="media-credits">
          Team badges and athlete photos are sourced from public sports media libraries under their respective
          licenses (author and license shown on each photo&apos;s info icon). Trademarks belong to their owners.
          By accessing or using PicklyPro, you automatically accept our Terms of Service and Privacy Policy.
        </p>
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2 pt-1">
          <Link href="/about" className="transition-colors hover:text-foreground">
            About
          </Link>
          <Link href="/analysis" className="transition-colors hover:text-foreground">
            Analysis
          </Link>
          <Link href="/tools" className="transition-colors hover:text-foreground">
            Calculators
          </Link>
          <Link href="/how-to-use" className="transition-colors hover:text-foreground">
            How to use our picks
          </Link>
          <Link href="/pricing" className="transition-colors hover:text-foreground">
            Pricing
          </Link>
          <Link href="/compare" className="transition-colors hover:text-foreground">
            Compare
          </Link>
          <Link href="/contact" className="transition-colors hover:text-foreground">
            Contact
          </Link>
          <Link href="/terms" className="transition-colors hover:text-foreground">
            Terms
          </Link>
          <Link href="/privacy" className="transition-colors hover:text-foreground">
            Privacy
          </Link>
          <Link href="/responsible-gambling" className="transition-colors hover:text-foreground">
            Responsible gambling
          </Link>
          <a href="mailto:support@picklypro.com" className="transition-colors hover:text-foreground">
            Support
          </a>
        </div>
      </div>
    </footer>
  )
}
