# Pickly — Production Launch Checklist (Firebase Auth + Stripe)

All application code for Firebase Authentication, server-side RS256 ID token
verification, Stripe Checkout (`$5/week`), Customer Portal, and Grade A paywall
is ready in this repository.

Follow these 3 steps once to enable live authentication and payments in
production.

---

## 1. Firebase Console (`signalsniper-85bf0`)

Open **Firebase Console → Project `signalsniper-85bf0` → Authentication**:

1. **Sign-in method**:
   - Enable **Email/Password**.
   - Enable **Google** (choose your project support email).
2. **Settings → Authorized domains**:
   - Click **Add domain** and add: `pickly-dashboard.vercel.app`
   - (Keep `localhost` for local testing.)

> The public Firebase Web SDK config is already baked into
> `sports-dashboard/.env.production` for Vercel builds.

---

## 2. Stripe Dashboard (Live or Test mode)

1. **Products → Add product**:
   - Name: `Pickly Premium (Grade A)`
   - Price: `$5.00` (or `€5.00`), **Recurring → Weekly**
   - Copy the **Price ID** (`price_...`).
2. **Developers → API keys**:
   - Copy the **Secret key** (`sk_live_...` or `sk_test_...`).
3. **Developers → Webhooks → Add endpoint**:
   - Endpoint URL: `https://pickly-67e87ed00f70.herokuapp.com/api/stripe/webhook`
   - Events to listen to:
     - `checkout.session.completed`
     - `customer.subscription.created`
     - `customer.subscription.updated`
     - `customer.subscription.deleted`
     - `invoice.payment_failed`
   - Copy the **Signing secret** (`whsec_...`).
4. **Settings → Billing → Customer portal**:
   - Enable the Customer Portal so subscribers can cancel or update their card
     directly from `/pricing`.

---

## 3. Heroku Config Vars (`pickly`)

Open **Heroku Dashboard → App `pickly` → Settings → Reveal Config Vars** (or
run `heroku config:set -a pickly ...`) and set:

| Variable | Value |
|---|---|
| `FIREBASE_PROJECT_ID` | `signalsniper-85bf0` |
| `FRONTEND_URL` | `https://pickly-dashboard.vercel.app` |
| `STRIPE_SECRET_KEY` | `sk_live_...` (or `sk_test_...`) |
| `STRIPE_PRICE_ID` | `price_...` |
| `STRIPE_WEBHOOK_SECRET` | `whsec_...` |

> No Firebase service account JSON is needed: `auth_middleware.py` verifies
> Firebase ID tokens locally using Google's official public X.509 certificates,
> and `subscription_store.py` syncs Stripe subscription status both on webhooks
> and via authoritative Stripe API lookup (`?refresh=1` on Checkout return).

---

## 4. Verify Live

1. Check `https://pickly-67e87ed00f70.herokuapp.com/api/health` — confirm:
   - `"authConfigured": true`
   - `"firebaseAuthConfigured": true`
   - `"stripeConfigured": true`
   - `"stripeWebhookConfigured": true`
2. Open `https://pickly-dashboard.vercel.app/pricing`, sign in with Google or
   email/password, complete a test/live checkout, and verify Grade A unlocks
   immediately on return.
