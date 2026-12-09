<!-- sell-kit:start -->
# Likeness License

[![CI](https://github.com/eliem08/likeness-license/actions/workflows/ci.yml/badge.svg)](https://github.com/eliem08/likeness-license/actions/workflows/ci.yml)

> **License your face and voice to AI companies safely, and get paid for it.**

**Who it's for:** Creators, actors and talent agencies.

**The problem:** AI companies want faces and voices, and talent has no safe way to say yes on their own terms or track how their likeness is used.

**What you get:** A likeness registry, licence terms with prohibited uses, signed licences that any licensee or platform can check against your registry, and royalty statements. Payouts go to owners through Stripe Connect, exactly once.

## Quickstart

Customers receive a release archive with the wheel and the examples. Python 3.10+ and no other dependencies.

```bash
pip install likeness_license-0.1.0-py3-none-any.whl
likeness-license owner-register "Ana Diaz" examples/sample-voice.txt --kind voice --uses advertising games --store likeness.json
likeness-license whose examples/sample-voice.txt --store likeness.json
likeness-license license "Ana Diaz" "Acme Ads" --use advertising --days 90 --store likeness.json
```

## Web app and API

Every command is also a JSON API endpoint and a browser form, served by the built-in web app.

```bash
likeness-license-web --port 8000          # then open http://127.0.0.1:8000
likeness-license-web keys create --label "first customer"   # prints an API key (stored hashed)
docker build -t likeness-license . && docker run -p 8000:8000 -e API_KEYS=sk_... -v likeness-license-data:/data likeness-license
```

Every API call needs `Authorization: Bearer <key>` once any key exists; a server on a public address refuses to start without one. Calls are rate-limited per key (60/min, `--rate`) and metered: `likeness-license-web usage` prints calls per key for billing.

Endpoints: `POST /api/demo`, `POST /api/check`, `POST /api/owner-register`, `POST /api/whose`, `POST /api/license`, `POST /api/verify`, `POST /api/revoke`, `POST /api/usage`, `POST /api/statement`, `POST /api/licenses`, `POST /api/payee-onboard`, `POST /api/payee-status`, `POST /api/payout-send`, plus `GET /healthz` and `GET /api/spec` (machine-readable field list).
Files are sent as `{"name": ..., "content": ...}`, folders as `{"files": [...]}` or a base64 zip.

## Deploy and sell

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/eliem08/likeness-license)

`render.yaml` (one click, above) and `fly.toml` (`fly launch --copy-config`) both run the Dockerfile with a persistent `/data` volume and a `/healthz` check.
To sell self-serve, set four variables and point a Stripe webhook at `https://<your-host>/billing/webhook` (events `checkout.session.completed` and `customer.subscription.deleted`):

| Variable | Example |
|---|---|
| `STRIPE_SECRET_KEY` | `sk_live_...` |
| `STRIPE_WEBHOOK_SECRET` | `whsec_...` |
| `STRIPE_PRICES` | `team=price_123,business=price_456` |
| `PUBLIC_URL` | `https://likeness-license.example.com` |
| `PLAN_QUOTAS` (optional) | `team=10000,business=250000` successful calls per key per month |

Buyers pick a plan on `/pricing`, pay on Stripe Checkout and see their API key once on the success page. Cancelling the subscription revokes the key. A selling server always requires a key.

## Pricing

Monthly plans start with a 14-day free trial. Prices in USD, billed monthly unless noted.

| Plan | Price | Includes |
|---|---|---|
| **Creator** | $19 per month | Register your likeness; Licence terms; Royalty statements |
| **Agency** | $299 per month | Up to 50 talent; Verification API; Revocation |
| **Studio** | Custom (per-licence fee, contact sales) | Licence talent at scale; Usage reporting; Royalty statements |

To start a trial or buy a plan, [request access](https://github.com/eliem08/likeness-license/issues/new?title=Likeness%20License%20trial&labels=sales).

Plan note: every plan runs the same software, and every API key unlocks all of it. Monthly call volumes are
enforced when `PLAN_QUOTAS` is set (see Deploy and sell); seat and agent limits are licence terms the code does
not enforce. Support, SLA and done-for-you items are services.

## Licence

Proprietary. Copyright (c) 2026 eliem08. All rights reserved. Use requires a paid plan or an active trial; see [LICENSE](LICENSE).
<!-- sell-kit:end -->

## What it does

- **Register** likeness assets (face sets, voice samples) by SHA-256 fingerprint
  — the raw media never has to leave the creator's device
- **Terms** per owner: allowed uses (`advertising`, `film`, `games`, `training`,
  `education`), territories, max duration, exclusivity, **hard prohibitions**
  (`political`, `adult`, `endorsement`, `deceased_impersonation`…), pricing
  (flat fee + per-1k-impressions / per-generation royalty)
- **Licence issuance**: validates the request against terms and existing
  exclusive licences, prices it, and returns a **signed certificate** (HMAC-SHA256)
- **Verify**: `verify(cert, use, territory, on_date)` → valid / reason
- **Usage reporting & royalties**: buyers report impressions/generations → statement
- **Revocation** (e.g. on breach) with a public revocation list

## Quickstart

```bash
pip install -e .
likeness-license demo
```

## Paying owners through Stripe Connect

The ledger says what is owed; these commands pay it:

```bash
likeness-license payee-onboard "Ana Diaz" --email them@example.com   # creates a Stripe Express account, prints its onboarding link
likeness-license payee-status "Ana Diaz"                                # can that account receive transfers yet?
likeness-license payout-send --dry-run                                  # who would be paid what
likeness-license payout-send                                            # pay it
```

- `payout-send` transfers each owner's licence fees and royalties, less anything already sent.
- Each transfer's Stripe idempotency key comes from the ledger's state, so running it twice, or retrying after a
  timeout, never pays twice.
- Payees still finishing Stripe's onboarding are skipped and named, and a failed transfer is reported, not
  recorded.
- Transfers are logged in `<store>.connect.json` beside the ledger.
- Set `CONNECT_STRIPE_KEY` to the platform's Stripe secret key. It is kept apart from `STRIPE_SECRET_KEY`,
  which the hosted server uses to sell its own plans. Also set `PUBLIC_URL`, where Stripe sends payees back
  after onboarding.
- Transfers draw on the platform's Stripe balance, so the buyers' money has to be collected there first
  (Checkout, Payment Links or invoices). Stripe refuses a transfer the balance cannot cover.
- It is built to Stripe's Connect API and tested against a stand-in, not yet against a live account.

## Copies of a registered photo are recognised

```bash
likeness-license owner-register maya examples/sample-face.jpg --kind face --uses advertising
likeness-license whose examples/sample-face-resaved.jpg
#   registered to maya: matches a copy of a registered photo (2 of 64 bits differ)
```

- **Copies match:** a face photo is fingerprinted by how it looks, not only by its exact bytes. Resized,
  re-saved as JPEG, brightened, lightly cropped and greyscale copies of the test photo were 0 to 3 bits from
  the original; different photos were more than 20 apart. A match needs 10 bits or fewer.
- **No double claims:** registering a copy of someone else's photo is refused as a dispute.
- **What it does not do:** it does not recognise the same person in a different photo. That needs a face
  model and is still on the roadmap, as is voice matching.
- **Formats:** standard JPEG and PNG (up to 4 megapixels), with no dependencies.
  - Progressive JPEG, WebP, HEIC and GIF register as the exact file only, and the output says so.
  - A phone's rotation flag is not applied, so a copy rotated by its metadata will not match.
- Tested on generated test photos, not yet on real talent photos.

## Anyone can check a licence (no API key)

`https://<your app>/verify` lets a studio, ad network or platform paste a certificate and see whether it covers
their use, territory and date, with the reason. Machines call
`/verify?cert=...&use=advertising&territory=us&format=json`. It reads the same registry as the API, so a
revoked licence fails at once. The page shows nothing beyond what the certificate itself contains.

This gives licensees a reason to ask talent for a certificate, and talent a reason to register.

## Roadmap

- Content credentials (C2PA) embedding licence IDs into generated media
- Detection side: scan the web for unlicensed uses of a registered face/voice
- Agency mode: talent agencies managing rosters, payout splits

## Development

Zero runtime dependencies; Python 3.10+.

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
python -m unittest discover -s tests -t .           # unit + CLI smoke tests
ruff check . && ruff format --check .               # lint + format
```

```
likeness_license/core.py       domain logic (pure, importable, fully tested)
likeness_license/__main__.py   CLI (`likeness-license ...` / `python -m likeness_license ...`)
tests/                unit tests + generated CLI smoke tests
```

CI runs lint and tests on Ubuntu and Windows across Python 3.10, 3.12 and 3.13.
Design, data model, trade-offs and production path: **[ARCHITECTURE.md](ARCHITECTURE.md)**.

Part of the [agent-economy](https://github.com/eliem08/agent-economy) portfolio (idea #28).
