import type { Metadata } from 'next'
import Link from 'next/link'
import { LegalPage } from '@/components/layout/LegalPage'

export const metadata: Metadata = {
  title: 'Terms of Service',
  description: 'Terms of Service for PicklyPro, a sports analytics subscription. 18+ only. Analyses, not guarantees.',
  alternates: { canonical: '/terms' },
  openGraph: { url: '/terms', title: 'Terms of Service | PicklyPro', description: 'Terms of Service for PicklyPro, a sports analytics subscription. 18+ only. Analyses, not guarantees.', siteName: 'Pickly', type: 'website' },
}

export default function TermsPage() {
  return (
    <LegalPage title="Terms of Service" updated="6 December 2026">
      <h2>1. Acceptance of these terms</h2>
      <p>
        By accessing, browsing, creating an account, or subscribing to PicklyPro, you <strong>automatically
        accept and agree</strong> to these Terms of Service and our <Link href="/privacy">Privacy Policy</Link>.
        If you do not agree, do not use the service.
      </p>

      <h2>2. Who we are</h2>
      <p>
        PicklyPro (&quot;we&quot;, &quot;us&quot;) is operated from Poland. Contact for support, billing and
        legal inquiries: <a href="mailto:support@picklypro.com">support@picklypro.com</a>.
      </p>

      <h2>3. What PicklyPro is and is not</h2>
      <p>
        PicklyPro is an <strong>analytics and information service</strong> about sports events. We publish
        statistics, model probabilities, expected value estimates and our own picks.
      </p>
      <ul>
        <li>We are <strong>not a bookmaker</strong>. We do not accept bets, hold stakes, settle wagers or pay out winnings.</li>
        <li>Everything we publish is an <strong>analysis, not a guarantee</strong>. Past results do not predict future results and you can lose money by following any pick.</li>
        <li>Odds shown come from third parties, may be delayed or wrong and are for information only.</li>
        <li>Nothing on PicklyPro is financial, investment or betting advice. You alone decide whether to place a bet, where and for how much.</li>
      </ul>

      <h2>4. Age and eligibility</h2>
      <p>
        You must be <strong>at least 18 years old</strong> (or the higher legal gambling age in your country) to
        create an account or subscribe. You are responsible for checking that sports betting is legal where you
        live and for using only licensed operators.
      </p>

      <h2>5. Account</h2>
      <p>
        You can sign up with e-mail and password or via third-party single sign-on. Keep your login details secret. You are
        responsible for activity on your account. We may suspend accounts used for abuse, scraping, sharing paid
        content or breaking these terms.
      </p>

      <h2>6. Premium subscription</h2>
      <ul>
        <li>
          Premium offers recurring USD plans shown on the <Link href="/pricing">Pricing</Link> page at checkout:
          <strong>Pro Weekly ($6.99/week)</strong>, <strong>Pro Monthly ($19.99/month)</strong>, and{' '}
          <strong>Pro Quarterly / 3-Month Season Pass ($44.99 every 3 months)</strong>. Each plan renews
          automatically at the selected interval until you cancel.
        </li>
        <li>Payments are handled securely by our third-party payment processor. We never see or store your full card number.</li>
        <li>You can <strong>cancel at any time</strong> in 1 click via the Billing Portal (Pricing page → Manage subscription). Cancellation stops the next renewal, and you keep access until the end of the current paid period.</li>
        <li>
          Premium is digital content supplied immediately. If you are an EU/EEA consumer, by starting the
          subscription you request immediate access and acknowledge that you lose the 14-day right of
          withdrawal for the period already started, to the extent permitted by law. This does not affect your
          other statutory rights.
        </li>
        <li>We may change the price for future periods. We will tell you before the change takes effect and you can cancel.</li>
      </ul>

      <h2>7. Acceptable use</h2>
      <p>
        Paid content is for your personal use. Do not resell, republish or automatically scrape it.
      </p>

      <h2>8. Availability and liability</h2>
      <p>
        The service is provided &quot;as is&quot;. Data may be incomplete, late or wrong, and the service may be
        unavailable at times. To the extent permitted by law we are not liable for betting losses or for
        decisions you make based on our content. Nothing in these terms limits liability that cannot be limited
        by law, including your rights as a consumer.
      </p>

      <h2>9. Privacy</h2>
      <p>
        How we handle personal data is described in our <Link href="/privacy">Privacy Policy</Link>.
      </p>

      <h2>10. Changes and law</h2>
      <p>
        We may update these terms. Continuing to use PicklyPro after updates takes effect constitutes automatic acceptance
        of the updated version. These terms are governed by the law of Poland, without removing the protection given
        to consumers by the law of their country of residence. EU consumers may also use the EU Online Dispute
        Resolution platform.
      </p>

      <h2>11. Contact</h2>
      <p>Questions about these terms: <a href="mailto:support@picklypro.com">support@picklypro.com</a>.</p>
    </LegalPage>
  )
}
