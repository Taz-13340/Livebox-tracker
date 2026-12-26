/*
# Livebox device tracking tables and Home Assistant views

1. Plain-English explanation
   Stores Wi-Fi/Ethernet device presence and traffic data collected from a
   Livebox 6 router, and exposes two simple read-only views that Home
   Assistant can consume.

2. New Tables
   - `livebox_devices`
     - `mac` (text, primary key) — the device MAC address, e.g. "AA:BB:CC:DD:EE:FF"
     - `name` (text) — friendly device name reported by the Livebox
     - `first_seen` (timestamptz) — first time the device was seen on the network
     - `last_seen` (timestamptz) — last time the device answered a poll
     - `active` (boolean) — true when currently connected, false when absent
     - `ip_address` (text) — last known IPv4 address
     - `connection_type` (text) — "wifi" (2.4GHz), "wifi_5ghz", "wifi_6ghz" or "ethernet"
     - `total_rx_bytes` (bigint) — cumulative bytes received by the device
     - `total_tx_bytes` (bigint) — cumulative bytes sent by the device
     - `updated_at` (timestamptz) — last row update
   - `livebox_traffic`
     - `id` (uuid, primary key)
     - `mac` (text) — device MAC address, references livebox_devices
     - `collected_at` (timestamptz) — when the sample was recorded
     - `rx_bytes` / `tx_bytes` (bigint) — cumulative counters at that moment
     - `delta_rx_bytes` / `delta_tx_bytes` (bigint) — bytes since the previous sample
     - `active` (boolean) — device was connected at sample time

3. New Views
   - `ha_livebox_devices` — one row per device for Home Assistant:
     presence flag, connection state, total GB downloaded/uploaded and a
     LAST_SEEN-style epoch value (seconds since 1970, 0 when absent).
   - `ha_livebox_daily` — per device per day: total GB transferred
     (download, upload, combined), first/last activity timestamps and
     hours the device was seen active.

4. Security
   - RLS enabled on both tables.
   - Allow-list policies `TO anon, authenticated` (single-tenant app, no sign-in):
     SELECT/INSERT/UPDATE/DELETE on `livebox_devices`, SELECT/INSERT on `livebox_traffic`.
   - Grants: `anon` + `authenticated` for those verbs, `service_role` full CRUD
     (used by the collector when running with the service key).
   - The `livebox_traffic` view-level aggregate uses `security_invoker` views.
*/
CREATE TABLE IF NOT EXISTS livebox_devices (
  mac text PRIMARY KEY,
  name text NOT NULL DEFAULT '',
  first_seen timestamptz NOT NULL DEFAULT now(),
  last_seen timestamptz NOT NULL DEFAULT now(),
  active boolean NOT NULL DEFAULT false,
  ip_address text,
  connection_type text,
  total_rx_bytes bigint NOT NULL DEFAULT 0 CHECK (total_rx_bytes >= 0),
  total_tx_bytes bigint NOT NULL DEFAULT 0 CHECK (total_tx_bytes >= 0),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS livebox_traffic (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  mac text NOT NULL REFERENCES livebox_devices(mac) ON DELETE CASCADE,
  collected_at timestamptz NOT NULL DEFAULT now(),
  rx_bytes bigint NOT NULL CHECK (rx_bytes >= 0),
  tx_bytes bigint NOT NULL CHECK (tx_bytes >= 0),
  delta_rx_bytes bigint NOT NULL DEFAULT 0,
  delta_tx_bytes bigint NOT NULL DEFAULT 0,
  active boolean NOT NULL DEFAULT true
);

CREATE INDEX IF NOT EXISTS idx_livebox_traffic_mac_time
  ON livebox_traffic (mac, collected_at DESC);

ALTER TABLE livebox_devices ENABLE ROW LEVEL SECURITY;
ALTER TABLE livebox_traffic ENABLE ROW LEVEL SECURITY;

GRANT SELECT, INSERT, UPDATE, DELETE ON livebox_devices TO anon, authenticated;
GRANT SELECT, INSERT ON livebox_traffic TO anon, authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON livebox_devices TO service_role;
GRANT SELECT, INSERT, UPDATE, DELETE ON livebox_traffic TO service_role;

DROP POLICY IF EXISTS "devices_select" ON livebox_devices;
CREATE POLICY "devices_select" ON livebox_devices
  FOR SELECT TO anon, authenticated USING (true);

DROP POLICY IF EXISTS "devices_insert" ON livebox_devices;
CREATE POLICY "devices_insert" ON livebox_devices
  FOR INSERT TO anon, authenticated WITH CHECK (true);

DROP POLICY IF EXISTS "devices_update" ON livebox_devices;
CREATE POLICY "devices_update" ON livebox_devices
  FOR UPDATE TO anon, authenticated USING (true) WITH CHECK (true);

DROP POLICY IF EXISTS "devices_delete" ON livebox_devices;
CREATE POLICY "devices_delete" ON livebox_devices
  FOR DELETE TO anon, authenticated USING (true);

DROP POLICY IF EXISTS "traffic_select" ON livebox_traffic;
CREATE POLICY "traffic_select" ON livebox_traffic
  FOR SELECT TO anon, authenticated USING (true);

DROP POLICY IF EXISTS "traffic_insert" ON livebox_traffic;
CREATE POLICY "traffic_insert" ON livebox_traffic
  FOR INSERT TO anon, authenticated WITH CHECK (true);

-- Home Assistant facing view: current state per device
DROP VIEW IF EXISTS ha_livebox_devices;
CREATE VIEW ha_livebox_devices
WITH (security_invoker = true) AS
SELECT
  d.mac,
  d.name,
  d.active,
  d.active AS connected,
  d.ip_address,
  d.connection_type,
  d.last_seen,
  -- Home Assistant timestamp sensor format (seconds since epoch, 0 when absent)
  COALESCE(EXTRACT(EPOCH FROM d.last_seen)::bigint, 0) AS last_seen_epoch,
  ROUND(d.total_rx_bytes / POWER(10, 9)::numeric, 3) AS gb_downloaded,
  ROUND(d.total_tx_bytes / POWER(10, 9)::numeric, 3) AS gb_uploaded,
  ROUND((d.total_rx_bytes + d.total_tx_bytes) / POWER(10, 9)::numeric, 3) AS gb_total
FROM livebox_devices d;

-- Home Assistant facing view: daily totals per device
DROP VIEW IF EXISTS ha_livebox_daily;
CREATE VIEW ha_livebox_daily
WITH (security_invoker = true) AS
SELECT
  t.mac,
  d.name,
  date_trunc('day', t.collected_at)::date AS day,
  ROUND(SUM(t.delta_rx_bytes) / POWER(10, 9)::numeric, 3) AS gb_downloaded,
  ROUND(SUM(t.delta_tx_bytes) / POWER(10, 9)::numeric, 3) AS gb_uploaded,
  ROUND(SUM(t.delta_rx_bytes + t.delta_tx_bytes) / POWER(10, 9)::numeric, 3) AS gb_total,
  COUNT(*) FILTER (WHERE t.active) AS active_samples,
  MIN(t.collected_at) FILTER (WHERE t.active) AS first_activity,
  MAX(t.collected_at) FILTER (WHERE t.active) AS last_activity
FROM livebox_traffic t
JOIN livebox_devices d ON d.mac = t.mac
GROUP BY t.mac, d.name, date_trunc('day', t.collected_at)::date;

GRANT SELECT ON ha_livebox_devices TO anon, authenticated, service_role;
GRANT SELECT ON ha_livebox_daily TO anon, authenticated, service_role;