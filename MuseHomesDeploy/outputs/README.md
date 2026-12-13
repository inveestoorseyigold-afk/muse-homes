# Muse Homes

Responsive product landing page for the direct-to-owner Nigerian property platform in the supplied blueprint. The brand lockup is **Muse Homes by Muse Tribe**: the supplied Muse Tribe logo remains intact, with Homes as the product descriptor.

The page follows the supplied references with a warm full-bleed property-photo hero, pill-shaped actions, a floating search panel, and calm editorial sections. It explains both renter and owner journeys, outlines the planned trust checks, clarifies rental costs, and answers common questions. The announcement band and floating sample-home label were removed to keep the first view focused. The hero uses an espresso overlay for legible copy; the rest of the page keeps the original warm ivory, black and Muse amber palette.

## Current visual direction

- **Character:** welcoming, confident and easy to use
- **Palette:** Muse Tribe cream, ink and amber, with large rounded controls and clear focus states
- **Type:** Inter for interface and reading text; Unbounded for headings
- **Accessibility:** each page has a skip-to-content link and a Larger text control remembered on the current device
- **Support:** a floating WhatsApp help link names the page the visitor is viewing
- **Signature:** the Muse Tribe wordmark and amber accent

The visual craft guidance was adapted from Unslop by Damir Sokolovsky (CC BY 4.0): https://heydamir.design/unslop

The shared visual overrides are in `muse-tribe.css`; page-wide accessibility and help controls are in `muse-tribe.js`. The supplied Muse Tribe mark, Muse Homes logo variants, and Bodija, Lekki and Ikoyi property photographs are included locally.

The saved design-reference HTML and CSS are Pinterest's wrapper around a pinned landing-page preview, not the original Figma site's source. The implementation uses the preview's composition and styling as guidance, while retaining Muse Homes content and assets.

## Open the site

For a visual-only look, open `index.html` in a browser. To use signup/sign-in, serve `outputs` over HTTP and run the API as described in `../apps/api/README.md`; a `file://` page cannot use the cookie-based API flow. The site photos are local. Google Fonts load from the web; fallback system fonts are included. The layout and interactions are plain HTML, CSS and JavaScript; there is no build step.

## Included in this front-end prototype

- Responsive landing page for renters and property owners, with distinct journey guides
- Trust and safety information that distinguishes planned checks from live functionality
- Rental-cost guidance, FAQs and a rebranded Muse Homes / Muse Tribe footer
- Location, property type and budget filters over clearly marked preview listings
- Save-home interaction and mobile navigation
- OTP signup/sign-in screen connected to FastAPI; local email codes use a loopback-only development inbox, while real SMS/email needs configured Termii/Postmark, Redis and a private OTP pepper
- Terms of Service and Privacy Policy pages linked throughout the site; review these drafts with qualified Nigerian counsel and privacy advisers before public launch
- Reduced-motion handling and restrained hero motion

## Not connected yet

The signup/sign-in screen calls the FastAPI OTP routes. Email OTP uses the configured Resend or Postmark provider and does not fall back to a local mock inbox. Phone OTP uses Termii when configured; development may use an explicit phone mock. A one-time code confirms access to a phone number or email; it does not verify a person’s identity. Successful signup creates a restricted account that must complete identity verification before protected renter or owner actions are enabled. NIN verification is not connected yet, so the page states that the identity step is still being completed. After a returning, verified user signs in, the page opens the renter or owner dashboard based on their account role. Configure the API using `../apps/api/README.md`. Renter/owner dashboards, listing submission, moderation, media uploads, messaging, inspections, tenancy agreements, escrow and payment release still need their API flows, provider integrations, and operational/legal review. The verification snippets in the supplied materials are useful starting points, but their heuristic image classification, in-memory duplicate store and placeholder storage/signature calls should not be treated as production controls.

The example homes, prices, amenities and locations are sample interface content, not live inventory or verified listings. Replace them with approved data before public launch.

## Muse Tribe brand and accessibility layer (6 December 2026)
Muse Homes now looks and feels like a Muse Tribe product and is easier to use for every age.
- `muse-tribe.css` (loaded after `styles.css` on every public page): Muse Tribe type (Unbounded headings, Inter text), cream/ink/yellow palette, floating glass navigation, pill buttons, rounded cards, darker text for contrast, 52px+ tap targets, clear keyboard focus. Editorial serif accents became the Muse Tribe yellow highlight.
- `styles.css`: every text size under 17px was raised one step, so reading text is never below 14px (body text 17px).
- `muse-tribe.js` (every public page): "Larger text" button in the navigation (remembered on the device), "Need help?" WhatsApp button to the Operations Lead naming the current page, "Skip to content" link, and "Muse Homes is a Muse Tribe product" in the footer.
- The previous version is saved unchanged in `../outputs-backup-2026-12-06/`.

### Update 2026-12-06: type scale, sign-up and dashboards
- Type matches musetribe.online: Inter body (17–19px), Unbounded headings, 14px smallest text. Tokens `--fs-*` live in `muse-tribe.css`.
- Sign-up (`auth.html`): "I'm new here / I have an account", a 2-step progress bar, big "Find a home / List a property" cards, one "Send my code" button, a large code box that confirms itself at 6 digits. `?role=landlord` pre-picks the owner option. Fits one screen on laptops and phones, also with Larger text. API calls in `auth.js` are unchanged.
- Dashboards: Muse Tribe cards and pill buttons; side-by-side panels so the overview fits one screen; owner checklist has Start buttons (identity check, add property); renter greeting follows the time of day.
