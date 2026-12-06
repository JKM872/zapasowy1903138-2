import type { Metadata } from 'next'
import { LegalPage } from '@/components/layout/LegalPage'

export const metadata: Metadata = {
  title: 'Privacy Policy',
  description: 'How PicklyPro processes personal data under the GDPR: account, payments, storage in your browser.',
  alternates: { canonical: '/privacy' },
  openGraph: { url: '/privacy', title: 'Privacy Policy | PicklyPro', description: 'How PicklyPro processes personal data under the GDPR: account, payments, storage in your browser.', siteName: 'Pickly', type: 'website' },
}

export default function PrivacyPage() {
  return (
    <LegalPage title="Privacy Policy" updated="6 December 2026">
      <h2>1. Controller</h2>
      <p>
        The controller of your personal data is PicklyPro (Poland). By accessing or using PicklyPro, you automatically accept
        this Privacy Policy and our Terms of Service. Contact for all privacy matters:{' '}
        <a href="mailto:support@picklypro.com">support@picklypro.com</a>.
      </p>

      <h2>2. What data we process and why</h2>
      <ul>
        <li>
          <strong>Account &amp; authentication</strong>: e-mail address, hashed password or third-party single sign-on
          identifier, display name and profile avatar provided by your sign-in provider if you choose social login,
          plus account creation and login timestamps. Purpose: creating and running your account. Legal basis:
          performance of a contract (Art. 6(1)(b) GDPR).
        </li>
        <li>
          <strong>Your saved picks and settings</strong>: picks you save in &quot;My Picks&quot; and your preferences.
          Purpose: providing the feature. Basis: contract.
        </li>
        <li>
          <strong>Payments &amp; billing</strong>: payment customer identifier, subscription status and billing period,
          and checkout e-mail. Card or wallet details are entered directly on our payment processor&apos;s hosted
          checkout and handled solely by that processor, and we never receive your full card number. Purpose: billing and
          access to Premium. Basis: contract and legal obligations for accounting (Art. 6(1)(c)).
        </li>
        <li>
          <strong>Technical logs</strong>: our hosting infrastructure records IP address, browser and request data in
          server logs for security and troubleshooting. Basis: legitimate interest (Art. 6(1)(f)).
        </li>
      </ul>
      <p>
        We use privacy-friendly, cookieless web analytics to measure aggregate page views and plan clicks.
        We do <strong>not</strong> use advertising trackers, analytics cookies or profiling for marketing, and we
        do not sell your data.
      </p>

      <h2>3. Cookies and browser storage</h2>
      <p>
        We only use storage that is strictly necessary for the service: the active login session kept in your
        browser&apos;s local storage, and a local cache of team logos. Our payment processor sets its own strictly
        necessary security cookies on its checkout page for fraud prevention. Because no non-essential cookies are
        used, we do not show a consent banner. If we ever add optional analytics or marketing tools we will ask for
        your consent first.
      </p>

      <h2>4. Processors and transfers</h2>
      <ul>
        <li>Authentication and cloud database infrastructure providers</li>
        <li>Payment processing and billing infrastructure providers</li>
        <li>Cloud web and API hosting infrastructure providers</li>
        <li>Third-party single sign-on identity providers (only if you choose social sign-in)</li>
      </ul>
      <p>
        Some service providers process data outside the EU/EEA, e.g. in the United States. Such transfers rely on
        the EU-US Data Privacy Framework or the European Commission&apos;s Standard Contractual Clauses.
      </p>
      <p>
        Match pages may embed live statistics widgets from third-party sports data providers. When those widgets
        load, the external widget provider receives your IP address and browser headers under its own privacy policy.
      </p>

      <h2>5. How long we keep data</h2>
      <p>
        Account data: while your account exists, and deleted within 30 days after you ask us to delete it. Payment
        records: as long as tax and accounting law requires (typically 5-10 years). Server logs: a short period
        set by the hosting providers.
      </p>

      <h2>6. Your rights (GDPR)</h2>
      <p>
        You have the right to access, rectify, erase and port your data, to restrict or object to processing, and
        to withdraw consent at any time. To use them, e-mail <a href="mailto:support@picklypro.com">support@picklypro.com</a> from the address on your account.
        We reply within one month. You may also complain to your data protection authority. In Poland, this is the
        President of the Personal Data Protection Office (UODO, uodo.gov.pl).
      </p>

      <h2>7. Children</h2>
      <p>PicklyPro is for adults aged 18+. We do not knowingly process data of minors.</p>

      <h2>8. Changes</h2>
      <p>We will update this page if our processing changes. The date above shows the latest version.</p>
    </LegalPage>
  )
}
