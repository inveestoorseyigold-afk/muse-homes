# Muse Homes implementation map

This map follows the supplied Direct-to-Owner platform manuscript. It separates product requirements from integrations that need provider credentials, operational evidence, or professional sign-off. The existing website and dashboards are static prototypes; this API is the start of the connected product.

## Product journey and backend work

| Manuscript area | Backend components | Status |
| --- | --- | --- |
| Session/JWT auth, rate limiting, TENANT/LANDLORD/ADMIN/LEGAL_OFFICER | OTP challenges, secure code/session hashing, provider delivery, provisional account lifecycle and role gates | Six-digit, 10-minute OTPs with challenge-bound HMAC storage, five guesses, three requests/contact/hour, 45-second resend cooldown, DND SMS then WhatsApp retry, optional async email verification, rotating 30-day HttpOnly web session and native session implemented; local mock inbox/rate limiter and provider adapters implemented. Production activation still needs credentials, Termii WhatsApp enablement/device, Redis/Celery, migrations, provider delivery verification and deployment hardening |
| NIN/BVN, selfie liveness and KYC vault | OTP-first account proof, explicit consent, official NIMC NINAuth or approved identity provider, liveness, minimal evidence, retention and audit | Consent/evidence fields, keyed-reference helper, authenticated identity-status endpoint and post-OTP onboarding page implemented; automatic decision policy requires OTP + provider confirmation + adult eligibility + liveness; AI flags only route to review. Provider initiation, accurate provider-specific consent, credentials, registered scopes, retention policy and privacy review remain |
| Property onboarding and field capture | Owner drafts, field-agent capture, geo metadata, charges/rules, private address, media/document storage | Partial schema; write routes and upload storage not implemented |
| Watermark/perceptual duplicate guard | Safe image decoding, SHA-256, difference hash, corner watermark clues, review result | Preflight service, persistence fields, Celery worker and manual-review outcomes implemented; upload route/private object bucket policy still needed |
| Amenity and structure tagging | Configured custom computer-vision model for ceilings, tiled floors, meters, fencing and road access | Rekognition custom-model adapter implemented; model/data set, AWS credentials and measured thresholds needed |
| Ownership-document OCR cross-match | OCR provider, document workflow, identity/address comparison, human review | Text extraction adapter and similarity evidence helper implemented; secure upload, identity-provider matching and reviewer workflow needed |
| Semantic and area-recommendation search | PostGIS geography, embeddings, budget and amenity ranking, area alternatives | PostGIS geography/GiST index, pgvector embedding storage and spatial/cosine query primitives added in migration 0009; embedding provider/model, ANN index benchmark, target-area/ranking data and API route remain |
| Fair-rent guidance | Comparable-rent data, neighborhood/time normalization, explainable range | Not implemented; reliable rental comparables needed |
| Verified inspections and credited passes | Booking states, pass ledger, in-person/video attendance, cancellations/refunds, address reveal policy | Not implemented; field operations and fee policy needed |
| Digital leases and signatures | State-specific templates, consent/signature evidence, immutable document versions, PDF generation | Agreement/signature evidence schema and provider port implemented; Nigerian counsel must approve templates and execution method |
| Escrow and handover | Inventory lock, escrow ledger, signed provider events, 6-digit handover OTP, dispute pause, release | State rules, escrow/ledger records and signature-checked event inbox implemented; no money movement; regulated custody/settlement and reconciliation must be confirmed |
| Messaging and anti-circumvention | Conversations, delivery receipts, private contact masking, NLP signal review and appeals | Conversation/message moderation schema implemented; delivery, NLP, contact masking and appeal workflow remain |
| Affordability and Rent-Now-Pay-Later | Explicit consent, minimum data, partner underwriting API, decision explanation | Not implemented; lending partner and lawful-data review needed |
| Video walkthrough and condition report | Private video upload, frame sampling, defect model, human confirmation, signed condition report | Condition-report schema implemented; video processing, defect model and evidence-retention rules needed |
| Disputes and maintenance triage | Case state machine, move-in baseline comparison, voice-note transcription, artisan dispatch and audit | Dispute and maintenance records implemented; case actions, transcription, vendor dispatch and operations needed |
| Renewal and rent adjustment | Lease reminders, consented renewal offer, market evidence, one-tap WhatsApp workflow | Renewal record implemented; market evidence and messaging workflows needed |
| Landlord boosts and relocation partners | Product catalogue, payment events, ranking rules, affiliate attribution | Not implemented; commercial partner terms needed |

## Implemented foundation

- FastAPI service, SQLAlchemy models, Alembic initial migration, configurable CORS/host allowlist, and liveness/readiness endpoints.
- Public search only returns available, approved listings and excludes exact street address and owner contact data.
- Account role, listing review, ownership and media models are a starting schema, not the manuscript's complete schema.
- Migration `0009_spatial_vector_core` adds `properties.location` (WGS84 geography, synchronized from latitude/longitude), `property_search_embeddings`, `escrow_transactions`, `handover_otps` and `media_audits`. Existing names are intentional: `accounts` represents users, `inspection_pass_entries` is the pass ledger, and `escrow_cases` plus `financial_ledger_entries` represent escrow state and posted money. The new payment-attempt table never substitutes for balanced ledger posting.
- PostgreSQL local Compose now builds PostGIS plus pgvector. Spatial and exact cosine-search primitives are in `muse_api.property_search`; approximate vector indexes remain deferred until the product chooses one embedding model/dimension. SQLite remains a local convenience, not a substitute for those PostgreSQL capabilities.
- NIN/BVN references remain keyed HMAC-SHA-256 digests (`identity_verifications.identity_hmac`), never raw numbers or ordinary unsalted hashes. Login and handover codes are challenge-bound keyed digests; plaintext OTPs are delivery-only.
- Auth migration `0010_dual_otp_sessions` adds optional email-verification challenge linkage/delivery state and `accounts.email_verified_at`. Production email workers receive challenge IDs only, generate the code after dequeue, store only its HMAC and send from worker memory. Local development delivery can expose a short-lived code only through the loopback test inbox.
- `services/media_analysis.py` performs bounded image decoding, SHA-256 and dHash checks, plus corner-contrast/edge evidence. A suspicious corner is a manual-review clue, not proof of agency watermarking. A duplicate match or watermark clue never publishes or rejects a property without review.
- `services/vision_provider.py` can call a configured AWS Rekognition custom model. No model ARN, training corpus, credentials or production API is included. Generic labels are intentionally not promoted to verified property attributes.
- `services/identity_workflow.py` defines the safe automation boundary: OTP comes first; identity-provider confirmation, explicit consent, adult eligibility and liveness are required for automatic verification. Ambiguous results or AI risk signals go to review. AI does not authenticate NINs or independently reject people. Raw NIN/BVN values must stay inside the approved identity provider's consent flow and must never be written to Muse's database or logs.

## Build order

1. Core spatial/vector and OTP lifecycle schema changes are in place through migration 0010; next wire the account, property/media, inspection, payment, handover and audit workflows to these records.
2. Implement auth/session security and provider-backed OTP before enabling write routes or connecting dashboards; then add NINAuth/approved KYC provider redirect and signed callback using registered scopes and explicit consent.
3. Implement owner and field-agent property capture, secure media/document storage, AI jobs and human review.
4. Implement tenant discovery, recommendations, inspection booking, masking and pass-credit ledger.
5. Implement legal templates, signatures, inventory lock and payment/escrow state machine after provider and counsel sign-off.
6. Add messaging, video checks, affordability partner, disputes, maintenance and renewals as individually consented and auditable services.
7. Connect the existing web dashboards and create the manuscript's React Native / Expo client.

## Required external decisions

The manuscript names provider options, not configured accounts. NIMC requires an approved integration path; registration, scopes, SDK/API details and terms must be confirmed before activation. Integration also needs credentials, sandbox access, callback URLs, data-processing terms, retention/deletion rules and explicit user-facing consent. The escrow flow additionally needs the exact custodian, permitted holding/settlement model, reconciliation owner, dispute authority and release rules. AI feature claims need a labeled Nigerian-property dataset and measured model performance. No credential or unresolved legal/financial term is replaced with a mock success path. NIN/BVN and biometrics are sensitive data: complete a privacy impact review and legal review before collecting real user data; identity workflows must be adult-eligible and include a way to challenge uncertain outcomes.

