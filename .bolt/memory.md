# Project memory

## Product intent & audience

- Home Assistant integration to track Wi-Fi devices on a Livebox 6 by MAC address: connection/presence times and per-device data transferred (bytes → GB).
- Single-user, self-hosted smart-home audience; user runs Home Assistant and has Supabase available.

## Brand personality & voice

- Not a customer-facing product; no brand identity needed.
- Assistant voice: candid about limitations (approximate Livebox counters, untested real hardware); troubleshooting asks for exact inputs (masked keys) to pinpoint issues.

## Visual design & UX direction

- No bespoke UI; UX is HA-native: setup via the Integrations UI (Supabase URL + anon key, validated on submit), sensors auto-created per device, new devices appear automatically.
- Config flow validation is user-friendly: accepts common pasting mistakes (dashboard URL, missing `https://`, trailing slash, database connection string) and auto-corrects them; distinguishes "invalid Supabase URL" from "key rejected" errors instead of a generic failure message.
- Sensor set per device: presence (with IP, connection type, last-seen attributes), GB down/up/total all-time, GB today (daily reset).

## Decisions, constraints & rationale

- Evolution: started as YAML + scripts, then converted to a real custom integration (`custom_components/livebox_tracker/`); old `home-assistant/livebox.yaml` remains but is superseded.
- Architecture: collector (`livebox-collector/index.mjs`) polls the Livebox 6 admin API and pushes to Supabase; HA integration reads Supabase views, never the Livebox directly.
- Collector must run on an always-on LAN device (Pi/NAS) — Livebox admin only responds from inside the home network.
- Collector is zero-dependency: Supabase client library replaced with Node built-in HTTP; runs with plain `node index.mjs` (Node ≥18), no npm/install step. Package files and vendored libs removed.
- User's target machine may lack npm/Node; if it can't run Node, fallback options (e.g. Python port) are open.
- Livebox auth uses the admin password; credentials (and Supabase keys) stay in secure local config, never committed. Supabase anon key entered via HA config flow, not files.
- Supabase holds current device state (presence, cumulative GB) and history (traffic samples → per-day GB); views expose data to HA.
- Totals are monotonic — a router reboot never resets them backwards.
- Known caveat: Livebox per-device traffic counters are approximate (Orange no longer guarantees accuracy).
- Encountered "could not reach the Supabase project" during config flow; most likely cause was entering the dashboard URL instead of the Project API URL (`https://xxxx.supabase.co` from Settings > API / Connect). Integration hardened to normalize such inputs and give specific error messages. HA needs outbound internet access to reach Supabase.

## Open questions & assumptions

- Integration and collector are untested against real Home Assistant / Livebox 6 hardware; first live run may reveal API field differences by firmware — user to paste any error for adjustment.
- Exact per-device traffic field names on the user's firmware still need real-world validation.
- Assumed user has a persistent always-on LAN device to host the collector; whether Node.js is installed there is unconfirmed (npm was missing on the machine tried).
- Whether the corrected Supabase URL/anon key now passes config flow validation is unconfirmed; if it still fails, user was asked to share the URL and key prefix (~6 chars, masked) for diagnosis.