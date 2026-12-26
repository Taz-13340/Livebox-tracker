# Project memory

## Product intent & audience

- Home Assistant integration to track Wi-Fi devices on a Livebox 6 by MAC address: connection/presence times and per-device data transferred (bytes → GB).
- Single-user, self-hosted smart-home audience; user runs Home Assistant and has Supabase available.

## Brand personality & voice

- Not a customer-facing product; no brand identity needed.
- Assistant voice in this project: candid about limitations (e.g., approximate Livebox counters, untested real hardware).

## Visual design & UX direction

- N/A (no UI). Deliverables are scripts, database schema/views, and ready-to-paste Home Assistant YAML.

## Decisions, constraints & rationale

- Architecture: local collector script (`livebox-collector/index.mjs`) polls the Livebox 6 admin API and pushes to Supabase; Home Assistant reads Supabase views, not the Livebox directly.
- Collector must run on an always-on device inside the home network (Raspberry Pi/NAS) — Livebox admin interface only responds from the LAN.
- Livebox auth uses the admin password (default: first 8 chars of the Wi-Fi key); credentials must be kept in secure local config, never committed.
- Supabase holds: current device state (presence, cumulative totals in GB) and history (traffic samples → per-day GB per device); two views expose data to HA.
- Totals are protected so a router reboot never resets them backwards (monotonic accumulation).
- HA sensors: presence per device, total GB down/up, GB today, plus an example "Phone at home" binary sensor (`home-assistant/livebox.yaml`).
- Dependency footprint kept minimal (single dependency for the collector).
- Known caveat: Livebox per-device traffic counters are approximate (Orange no longer guarantees accuracy).

## Open questions & assumptions

- Collector code is untested against a real Livebox 6 — first live run may reveal API field differences by firmware; user asked to paste any poll error for adjustment.
- Exact per-device traffic field names on the user's firmware still need real-world validation.
- Assumed user has a persistent always-on device in the LAN to host the collector.