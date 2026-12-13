# Muse Homes on Vercel

This deployment is a separate Vercel project named `muse-homes`. Its frontend is `outputs/`; the FastAPI application is `apps/api/`. The domain to attach is `homes.musetribe.online`. Do not attach or change `www.musetribe.online`.

## Deployment shape

- The Vercel project root is this repository root.
- `main.py` exposes the FastAPI app and adds `apps/api/src` to Python's import path.
- `requirements.txt` installs the API dependencies from `apps/api/requirements.txt`.
- On Vercel, FastAPI mounts the `outputs/` pages at `/` after the health and `/api/v1` routes. Vercel's FastAPI preset can promote the mounted static files to its CDN.
- `outputs/api-config.js` keeps localhost/private-LAN development on port 8000 and selects same-origin `/api/v1` on public HTTPS hosts.
- `.vercelignore` excludes local `.env` files, database files, local Python environments and zip exports. Never upload or commit secret values.

## Vercel project settings

Create/import a **new** project for Muse Homes, set its Root Directory to the repository root, Framework Preset to FastAPI (or let Vercel detect the root `main.py`), and use `muse-homes` as the project slug. Keep `www.musetribe.online` assigned to its existing project.

Set the following variables for Production and Preview as applicable. Enter secrets directly into Vercel's encrypted Environment Variables UI; do not put their values in this file or in Git.

### Required for the web app and OTP

| Variable | Value or purpose |
| --- | --- |
| `APP_ENV` | `production` |
| `DATABASE_URL` | Connection URL for managed PostgreSQL with PostGIS and pgvector enabled; use the `postgresql+psycopg://...` form. |
| `ALLOWED_ORIGINS` | `https://homes.musetribe.online,https://muse-homes.vercel.app` plus any stable project Preview origin that needs cross-origin access. Same-origin frontend API calls do not need CORS. |
| `ALLOWED_ORIGIN_REGEX` | `https://muse-homes(?:-[a-z0-9-]+)*\.vercel\.app` (limits cross-origin Preview access to the `muse-homes` Vercel project slug). |
| `TRUSTED_HOSTS` | `homes.musetribe.online,muse-homes.vercel.app,*.vercel.app` |
| `OTP_PEPPER` | Generate a long random secret. Keep it stable across deploys; it protects OTP digests and rate-limit identifiers. |
| `IDENTITY_HMAC_KEY` | Generate a separate long random secret. Keep it stable; it protects identity-number digests. |
| `EMAIL_OTP_PROVIDER` | `resend` |
| `RESEND_API_KEY` | Resend API key with permission to send from the verified Muse Tribe domain. |
| `RESEND_SENDER` **or** `EMAIL_FROM` | Verified sender, e.g. `Muse Homes <noreply@musetribe.online>`. |
| `CELERY_BROKER_URL` | TLS Redis URL for the production queue (usually `rediss://...`). |

### Required outside Vercel for production email OTP

Run a persistent Celery worker connected to the same Redis and PostgreSQL services. Production email OTP queues only the challenge ID; a running worker creates and sends the code. Vercel Functions do not keep a Celery worker process alive. Give the worker the same `DATABASE_URL`, `CELERY_BROKER_URL`, `OTP_PEPPER`, `EMAIL_OTP_PROVIDER`, `RESEND_API_KEY`, and `RESEND_SENDER`/`EMAIL_FROM` values.

Apply migrations to the production database once, before opening the site: from `apps/api`, install `requirements.txt`, then run `alembic upgrade head` with the production `DATABASE_URL` securely supplied to that command. Vercel does not run these migrations automatically.

### Add only when activating these integrations

- Termii: `TERMII_API_KEY`, `TERMII_BASE_URL`, `TERMII_SENDER_ID`; for WhatsApp fallback also `TERMII_WHATSAPP_DEVICE` and `TERMII_WHATSAPP_OTP_ENABLED=true` after Termii enables the service.
- Dojah identity: `DOJAH_APP_ID`, `DOJAH_SECRET_KEY`, `DOJAH_BASE_URL`, `KYC_MOCK_MODE=false` only after production Dojah credentials and consent flow are ready.
- Paystack: `PAYSTACK_SECRET_KEY`, `PAYSTACK_WEBHOOK_SECRET`.
- Private media storage: `OBJECT_STORAGE_ENDPOINT`, `OBJECT_STORAGE_BUCKET`, `OBJECT_STORAGE_ACCESS_KEY`, `OBJECT_STORAGE_SECRET_KEY`.
- Rekognition media inspection, if enabled: `AWS_REGION`, `REKOGNITION_PROJECT_VERSION_ARN` and the appropriate AWS credentials/role arrangement.

There is no generic `SECRET_KEY` setting in this API. The persistent secrets it currently needs are `OTP_PEPPER` and `IDENTITY_HMAC_KEY`; do not invent or expose a single shared secret in place of them.

## Custom domain and Cloudflare

In the new Vercel project's **Settings → Domains**, add only `homes.musetribe.online`. Vercel will display the DNS record tailored to this project. In Cloudflare, create the record exactly as Vercel displays it; for a subdomain this is normally a `CNAME` with **Name** `homes` and **Target** equal to the Vercel-provided project CNAME. Use DNS-only (grey cloud) while Vercel verifies the domain and provisions TLS. Leave every `www` record untouched.

The project-specific CNAME target cannot be determined before Vercel creates/assigns the project and domain. Do not substitute a guessed target; copy the exact value from Vercel's domain screen, then verify the domain there. Vercel documents using the assigned project CNAME for external DNS providers: <https://vercel.com/docs/domains/set-up-custom-domain>.

## Launch checks

1. Confirm Production variables and the persistent Celery worker are ready.
2. Apply migrations and confirm PostGIS/pgvector extensions exist.
3. Deploy a Preview first; check `/`, `/auth.html?mode=signup`, `/health/ready`, and `/api/v1` routes. Preview OTP tests must use a designated test inbox, not an unapproved real user's address.
4. Add `homes.musetribe.online`, apply the exact Vercel-provided Cloudflare CNAME, and wait for domain/TLS verification.
5. After production is healthy, send one OTP to the designated test inbox and test sign-up, sign-in for the same account, and sign-in rejection for an unregistered contact. A successful OTP only verifies contact access; KYC, listings, payments and escrow still depend on the separate providers and workflows above.
