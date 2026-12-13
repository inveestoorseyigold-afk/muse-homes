# Muse Homes API

This is the first backend slice for the Muse Homes prototype. It establishes a FastAPI service, a SQLAlchemy data layer, an Alembic migration, health endpoints, and public search over approved, available property records.

## Local setup

Use Python 3.11 or later. Docker is optional for local OTP. From `apps/api`:

```powershell
python -m pip install --target .python-packages -r requirements-otp-local.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
$env:PYTHONPATH = (Resolve-Path .python-packages).Path + ';src'
python -m uvicorn muse_api.main:app --reload
```

For a no-Docker OTP setup, set these development values in `.env`:

```dotenv
APP_ENV=development
DATABASE_URL=sqlite:///./muse_homes.db
DEV_OTP_EMAIL_ENABLED=true
DEV_OTP_EMAIL_TRANSPORT=memory
DEV_OTP_MEMORY_RATE_LIMIT_ENABLED=true
```

Set `OTP_PEPPER` to a private random value using the command below. These minimal packages install to `.python-packages` inside the project, not system-wide. With SQLite in development, the API creates its schema at startup; do not run the PostgreSQL migrations against this local database. The memory inbox and rate limiter are development conveniences only; both reset when the API restarts. Production must use PostgreSQL, Redis and real delivery providers.

### Run the account page locally

After the API setup above, use two terminals for the browser signup/sign-in flow. In terminal one, start the API with Uvicorn. In terminal two, serve the page from the repository root:

```powershell
python -m http.server 5500 --directory outputs
```

Open `http://localhost:5500` (or `http://localhost:5500/auth.html?mode=signup`). `outputs/api-config.js` points localhost pages at `http://localhost:8000/api/v1`; deployed sites should route `/api/v1` through a same-site HTTPS reverse proxy or explicitly set `window.MUSE_API_BASE` before `auth.js` loads. The API origin must be an exact entry in `ALLOWED_ORIGINS`; the example already includes `http://localhost:5500` and `http://127.0.0.1:5500`. Do not open the account page through `file://`.

The no-install development inbox is served by the API itself, only on loopback and only when `APP_ENV=development`. It is only used for explicitly mocked phone codes; email OTP never falls back to the inbox and requires a configured provider. After copying `.env.example`, set `OTP_PEPPER` to a strong random value; from `apps/api`, you can fill the blank value without printing the generated secret:

```powershell
python -c "import secrets; from pathlib import Path; p=Path('.env'); s=p.read_text(encoding='utf-8'); p.write_text(s.replace('OTP_PEPPER=', 'OTP_PEPPER='+secrets.token_urlsafe(48), 1), encoding='utf-8')"
```

Open `http://localhost:5500/auth.html?mode=signup`. For real email delivery, set `EMAIL_OTP_PROVIDER=resend`, `RESEND_API_KEY`, and `RESEND_SENDER` (or `EMAIL_FROM`), then restart the API. Resend requires a verified sending domain for real recipients. Production email verification requires PostgreSQL, Redis/Celery worker availability, and Resend credentials; only the challenge ID enters the queue, and the worker creates the code. Postmark remains available by setting `EMAIL_OTP_PROVIDER=postmark` and configuring `POSTMARK_SERVER_TOKEN` and `POSTMARK_SENDER`. For real SMS delivery, configure `TERMII_API_KEY`, the account-specific HTTPS `TERMII_BASE_URL` from the Termii dashboard, and an approved `TERMII_SENDER_ID`. For WhatsApp retries, Termii must enable WhatsApp OTP on the account and supply a WhatsApp device name; set `TERMII_WHATSAPP_OTP_ENABLED=true` only after enablement and configure `TERMII_WHATSAPP_DEVICE`. Do not commit `.env` or use real identity details in development; use test contacts and fabricated profile data.

### Team testing on a private network

Serve the frontend and API on a trusted private LAN with host `0.0.0.0`, open TCP ports 5500 and 8000 only to that LAN in Windows Firewall, then use `http://<LAN-IP>:5500/auth.html?mode=signup`. The frontend selects the API at the same LAN IP on port 8000. Set `ALLOWED_ORIGINS` to include the exact frontend origin (`http://<LAN-IP>:5500`) and add the API LAN IP to `TRUSTED_HOSTS`; restart the API after changing these values. Real OTP testing also requires valid Resend or Termii credentials. For teammates outside the LAN, use a temporary HTTPS tunnel or deployed HTTPS host with `/api/v1` reverse-proxied to the API; configure exact allowed origins and hostnames and use secure cookies in that environment. Do not expose the development server directly to the public internet.

The example environment points to PostgreSQL. For an isolated local run without PostgreSQL, set `DATABASE_URL=sqlite:///./muse_homes.db` in `.env`. SQLite is for local development only; production should use PostgreSQL.

## API in this slice

- `GET /health/live` — process liveness.
- `GET /health/ready` — database, rate-limit service, OTP secret and delivery-channel readiness for the selected environment.
- `GET /api/v1/properties` — paginated search of approved, available listings. Filters: `city`, `neighbourhood`, `property_type`, `bedrooms_min`, and `monthly_budget_max_ngn`.
- `POST /api/v1/auth/otp/start` — request a signup or sign-in code using a phone number or email. Signup also takes the person’s name and chosen role (`TENANT` or `LANDLORD`).
- `POST /api/v1/auth/otp/verify` — confirm contact access, create a restricted pending-verification account if needed, or open a session. Web clients receive an HttpOnly cookie; native clients can request a bearer token.
- `POST /api/v1/auth/otp/{challenge_id}/resend` — resend after the 45-second cooldown; phone retries switch to Termii WhatsApp OTP and are still subject to the three-requests-per-contact-per-hour limit.
- `POST /api/v1/auth/email/otp/start` and `/verify` — optionally verify an email on an authenticated account; this is separate from phone sign-in and does not block browsing. Email codes are valid for ten minutes.
- `POST /api/v1/auth/session/refresh`, `GET /api/v1/auth/me` and `POST /api/v1/auth/sign-out` — rotate a 30-day session, inspect the current account or revoke the current session.
- `GET /api/v1/identity/status` — authenticated, account-scoped identity status for the post-OTP handoff. It never accepts or returns raw NIN/BVN values; provider initiation and consent remain unavailable until an approved provider and its exact disclosure copy are configured.

Phone/email challenges use a cryptographically random six-digit code, expire after ten minutes, allow at most five guesses, and are limited to three sends per contact per hour. The database stores only a challenge-bound HMAC-SHA-256 digest keyed by `OTP_PEPPER`; delivery status and provider references contain no code. Email verification is optional and does not gate browsing or phone authentication. Email delivery is asynchronous in production: Celery receives the challenge UUID only, then generates and sends the code in the worker. Web sign-in sets a rotating 30-day `HttpOnly`, `SameSite=Lax` refresh-session cookie and checks the request `Origin` for state-changing cookie-authenticated calls. Native clients receive a 30-day bearer-style session token for secure OS storage. Do not store web session tokens in browser storage. Production requires HTTPS, an exact origin allowlist, a same-site API/reverse-proxy setup, Redis, a running Celery worker, and a review of cookie/CSRF deployment settings. OTP confirms control of the contact method only; it does not verify identity or property ownership.

The public response deliberately excludes exact street addresses and owner contact details. Search returns no seeded sample inventory. OTP signup/sign-in is connected to the account page when the API and delivery providers are configured. A successful signup creates a `PENDING_VERIFICATION` account; it cannot use renter/owner actions until a separate identity process approves it. NIN verification, owner listing submission, moderation, uploads, inspections, agreements and payment flows still need their provider integrations, authorized API routes and operating rules. There is no live NIN connection in this build.

## Data and migration

The migrations create accounts and roles, property/media/review records, verification and AI jobs, OTP challenges and hashed sessions, inspection bookings and pass entries, agreements and signatures, escrow and its ledger, webhook receipts, messages, disputes, condition reports, maintenance requests and renewals. Migration `0009_spatial_vector_core` enables PostGIS and pgvector, adds a geography point and GiST index to properties, and adds semantic embedding storage, provider payment attempts, hashed handover OTP challenges, and media audit records. Migration `0010_dual_otp_sessions` adds optional email verification and OTP delivery lifecycle fields. `accounts` is the user table; `inspection_pass_entries` is the inspection-pass ledger; `escrow_cases` plus `financial_ledger_entries` are the escrow state and immutable balance ledger. These existing tables remain the source of truth rather than introducing duplicate copies under new names.

For PostgreSQL development, `docker-compose.yml` builds the local PostGIS image with pgvector installed. Apply schema changes from `apps/api` with `alembic upgrade head` after starting the database. This is a PostgreSQL migration; the SQLite `create_all` path is only a local convenience and cannot provide geographic/vector search behavior. Example primitives are in `src/muse_api/property_search.py`: radius queries use WGS84 geography and return only approved, available properties; semantic search uses cosine distance and requires an embedding model name and matching dimensions. The embedding model and dimension are intentionally not hard-coded yet. The table supports exact ranking; add an approximate-nearest-neighbor index only after choosing and standardizing the model/dimension, then benchmark against the expected listing count.

`escrow_transactions` records idempotent payment attempts and provider references; it does not itself credit balances. Only a verified provider webhook should advance a payment, and ledger posting remains a separate balanced operation. `handover_otps` stores a keyed SHA-256 digest with expiry, attempt limits and one active code per recipient/escrow. The existing `auth_challenges.code_hash` follows the same no-plaintext rule. Media audit rows retain file/perceptual hashes, provider/model metadata and review results, not image bytes. Treat automated flags as review evidence, not proof that a listing is fraudulent.

## Security boundary

This service is a development foundation, not a production-ready deployment. Local OTP mock delivery works only in development and does not contact Termii or Resend. Real delivery still requires approved provider accounts and credentials; production additionally requires Redis and a running Celery worker for asynchronous email verification. Termii uses its account-specific HTTPS base URL and the transactional DND SMS route. WhatsApp delivery is account-gated: get Termii to enable WhatsApp OTP and configure its device before enabling the route. Verify provider delivery from their dashboards before launch. KYC, e-sign, Rekognition custom model and payment credentials are not set. The payment callback only verifies and stores a digest of a signed event for reconciliation; it does not change escrow balances. Identity verification needs explicit consent, an approved NIMC identity path/provider, liveness, and a user challenge/review path. OTP proves control of the contact only. NIN confirms identity only; it does not prove property ownership. Raw NIN/BVN values must not be stored or logged by Muse. The existing `identity_verifications.identity_hmac` uses keyed HMAC-SHA-256 (a secret-keyed SHA-256 construction) because an ordinary unsalted or salt-only hash of an 11-digit identifier can be guessed offline. Keep the key in deployment secret storage and never emit it to logs. Do not use real identity data in development. Before production, add provider callback validation, per-route permissions, database row-level access review, a full CSRF/cookie deployment review, immutable double-entry ledger posting, provider transaction verification, private object bucket policies, privacy impact and retention controls, backups, monitoring and deployment hardening. Do not put production secrets in `.env.example` or commit `.env`.

For local MinIO, create a private `muse-private-media` bucket through the console at `http://localhost:9001`. The credentials in `.env.example` and Compose are development-only; replace them before sharing the environment.

