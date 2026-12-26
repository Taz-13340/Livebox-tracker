# Livebox 6 Wi-Fi & traffic tracker for Home Assistant

What this project does:

1. **`livebox-collector/`** — a small script you run on a device inside your
   home network (Raspberry Pi, NAS, always-on PC). It logs into the Livebox 6
   admin API (sysbus), lists every device by MAC address, and records:
   - presence: currently connected, first/last seen time
   - connection type: Wi-Fi 2.4/5/6 GHz or Ethernet
   - total GB downloaded/uploaded per device (cumulative counters)
   - per-day GB transferred (stored as samples, aggregated in the database)

2. **Supabase** — two tables (`livebox_devices`, `livebox_traffic`) plus two
   ready-made views Home Assistant reads: `ha_livebox_devices` (current
   state per device) and `ha_livebox_daily` (GB per device per day).

3. **`home-assistant/livebox.yaml`** — Home Assistant configuration that
   turns each tracked MAC into presence and GB sensors.

## Running the collector

The Livebox admin API only answers from inside your home network, so the
collector cannot run in the cloud. On your Raspberry Pi / NAS:

```bash
npm install @supabase/supabase-js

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
- `home-assistant/livebox.yaml` is a starting point: replace
  `YOURPROJECT` and the example MAC with real values.
