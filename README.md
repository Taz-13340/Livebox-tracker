# Livebox 6 Wi-Fi & traffic tracker for Home Assistant

Tracks every device on your Livebox 6 by MAC address: presence (connected
now, first/last seen) and data transferred (GB downloaded / uploaded /
total, plus GB today).

## Architecture

1. **`livebox-collector/`** — a small script you run on a device inside
   your home network (Raspberry Pi, NAS, always-on PC). It logs into the
   Livebox 6 admin API (sysbus), lists every device by MAC address, and
   pushes presence + traffic to Supabase. The Livebox API is local-only,
   so this piece cannot run in the cloud.
2. **Supabase** — stores current device state and traffic history. Two
   views expose it: `ha_livebox_devices` (current state per device) and
   `ha_livebox_daily` (GB per device per day).
3. **`custom_components/livebox_tracker/`** — a Home Assistant custom
   integration that reads those views and creates, for every device:
   - a presence binary sensor (on = currently connected)
   - 3 sensors: GB downloaded, GB uploaded, GB total (all-time)
   - 3 sensors: GB today, split the same way

## Installing the Home Assistant integration

1. Copy the `custom_components/livebox_tracker/` folder into the
   `custom_components/` folder of your Home Assistant configuration
   (create it if needed), then restart Home Assistant.
2. Go to Settings > Devices & Services > Add Integration, search for
   "Livebox Tracker", and enter your Supabase project URL and anon key
   (both are in your Supabase dashboard, Settings > API).
3. Devices and sensors appear automatically for every MAC the collector
   has seen — no per-device configuration needed.

## Running the collector

Requires only Node.js (v18 or newer) — no packages to install. On your
Raspberry Pi / NAS (inside the home network):

```bash
LIVEBOX_PASS="your-livebox-admin-password" \
SUPABASE_URL="https://YOURPROJECT.supabase.co" \
SUPABASE_SERVICE_KEY="your-service-role-key" \
node index.mjs
```

Run it under systemd, pm2, or Docker so it keeps running. Default poll is
every 60 seconds; traffic samples are stored every 15 minutes.

Notes:
- The Livebox admin password is usually the first 8 characters of your
  Wi-Fi key, unless you changed it.
- Per-device traffic counters on Livebox firmwares are known to be
  approximate; totals are kept as a running maximum so a Livebox reboot
  never makes the totals go backwards.
- `home-assistant/livebox.yaml` is the older YAML-only variant. The
  custom integration replaces it — you don't need both.
