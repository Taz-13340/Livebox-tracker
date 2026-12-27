#!/usr/bin/env node
/**
 * Livebox 6 -> Supabase collector
 *
 * Polls the Livebox sysbus API for Wi-Fi devices, tracks presence
 * (first/last seen, active flag) and cumulative per-device traffic, and
 * pushes everything to Supabase so Home Assistant can read it.
 *
 * Run on any always-on machine INSIDE your home network (Raspberry Pi,
 * NAS, or anything that can reach 192.168.1.1). The Livebox API is
 * local-only.
 *
 * Env:
 *   LIVEBOX_URL       (default http://192.168.1.1)
 *   LIVEBOX_USER      (default admin)
 *   LIVEBOX_PASS      (required) Livebox admin password
 *   SUPABASE_URL      (required)
 *   SUPABASE_SERVICE_KEY (required) service role key
 *   POLL_INTERVAL     seconds between polls, default 60
 *   TRAFFIC_LOG_EVERY poll cycles between traffic samples, default 15
 */

import fs from 'node:fs';
import path from 'node:path';

// ---------------------------------------------------------------- config

const LIVEBOX_URL = (process.env.LIVEBOX_URL || 'http://192.168.1.1').replace(/\/+$/, '');
const LIVEBOX_USER = process.env.LIVEBOX_USER || 'admin';
const LIVEBOX_PASS = process.env.LIVEBOX_PASS || '';
const SUPABASE_URL = process.env.SUPABASE_URL || '';
const SUPABASE_KEY = process.env.SUPABASE_SERVICE_KEY || '';
const POLL_INTERVAL = Math.max(10, Number(process.env.POLL_INTERVAL || 60));
const TRAFFIC_LOG_EVERY = Math.max(1, Number(process.env.TRAFFIC_LOG_EVERY || 15));
const STATE_FILE =
  process.env.STATE_FILE ||
  path.join(path.dirname(new URL(import.meta.url).pathname), 'state.json');

if (!LIVEBOX_PASS) {
  console.error('LIVEBOX_PASS is required (your Livebox admin password).');
  process.exit(1);
}
if (!SUPABASE_URL || !SUPABASE_KEY) {
  console.error('SUPABASE_URL and SUPABASE_SERVICE_KEY are required.');
  process.exit(1);
}

// ---------------------------------------------------------------- livebox client

let contextId = null;
let sessionCookie = null;

async function liveboxFetch(url, body, headers) {
  const res = await fetch(url, { method: 'POST', body, headers });
  const text = await res.text();
  let json = null;
  try {
    json = JSON.parse(text);
  } catch {
    /* non-JSON error page */
  }
  return { status: res.status, json, text: text.slice(0, 400) };
}

async function liveboxCall(service, method, parameters = {}, retry = true) {
  const headers = { 'Content-Type': 'application/x-sah-ws-4-call+json' };
  if (contextId) headers['X-Context'] = contextId;
  if (sessionCookie) headers['Cookie'] = sessionCookie;

  const payload = JSON.stringify({ service, method, parameters });
  const res = await liveboxFetch(`${LIVEBOX_URL}/ws`, payload, headers);
  const result = res.json && res.json.result;

  const needsReauth = !res.json || !result || result.errno === 7 || result.status === false;
  if (needsReauth && retry) {
    await liveboxLogin();
    return liveboxCall(service, method, parameters, false);
  }
  if (!res.json || !result) {
    throw new Error(`Livebox ${service}:${method} bad response (HTTP ${res.status}): ${res.text}`);
  }
  if (result.status === false || result.errno === 7) {
    throw new Error(`Livebox ${service}:${method} failed (errno ${result.errno}): ${res.text}`);
  }
  return result.data || {};
}

async function liveboxLogin() {
  contextId = null;
  sessionCookie = null;

  const auth = JSON.stringify({
    service: 'sah.Device.Information',
    method: 'createContext',
    parameters: {
      applicationName: 'webui',
      username: LIVEBOX_USER,
      password: LIVEBOX_PASS,
    },
  });

  // Livebox 6 firmware: x-sah-ws-4-call+json with X-Sah-Login header
  let res = await liveboxFetch(`${LIVEBOX_URL}/ws`, auth, {
    'Content-Type': 'application/x-sah-ws-4-call+json',
    Authorization: 'X-Sah-Login',
  });

  let data = res.json && res.json.data;
  if (!data || !data.contextID) {
    // Older firmware style
    res = await liveboxFetch(`${LIVEBOX_URL}/ws`, auth, {
      'Content-Type': 'application/x-sah-ws-1-call+json',
      Authorization: 'X-Sah-Login',
    });
    data = res.json && res.json.data;
  }

  if (!data || !data.contextID) {
    throw new Error(`Livebox login failed: ${res.text}`);
  }

  contextId = data.contextID;
  const setCookie = res.headers.get('set-cookie');
  if (setCookie) sessionCookie = setCookie.split(';')[0];
  console.log(`Livebox session established (${contextId.slice(0, 8)}...)`);
}

// ---------------------------------------------------------------- device mapping

const MAC_RE = /^[0-9A-F]{2}(:[0-9A-F]{2}){5}$/;

function isWiFi(device) {
  return Boolean(
    device.WiFiMode ||
      device.WiFiBand ||
      device.ChannelDownstream ||
      device.SignalStrength !== undefined ||
      device.SSIDName
  );
}

function wifiBand(device) {
  const band = String(device.WiFiBand || '');
  if (band.includes('6')) return 'wifi_6ghz';
  if (band.includes('5')) return 'wifi_5ghz';
  if (isWiFi(device)) return 'wifi';
  return 'ethernet';
}

function isDeviceActive(device) {
  if (typeof device.Active === 'boolean') return device.Active;
  if (typeof device.Status === 'boolean') return device.Status;
  if (device.LastActi !== undefined) {
    // LastActi: seconds since last activity; stale means not present
    return Number(device.LastActi) < POLL_INTERVAL * 2;
  }
  return false;
}

function mapDevice(raw) {
  const mac = String(raw.PhysAddress || '').toUpperCase();
  if (!MAC_RE.test(mac)) return null;
  return {
    mac,
    name: raw.Name || raw.HostName || raw.DiscoverHostName || mac,
    active: isDeviceActive(raw),
    ip: raw.IPAddress || null,
    type: wifiBand(raw),
    rx: Number(raw.RxBytes) || 0,
    tx: Number(raw.TxBytes) || 0,
  };
}

function extractDevices(devicesData) {
  const out = [];
  for (const [key, value] of Object.entries(devicesData || {})) {
    if (!key.startsWith('Devices.Device')) continue;
    const device = mapDevice(value);
    if (device) out.push(device);
  }
  return out;
}

// ---------------------------------------------------------------- state (traffic deltas)

function loadState() {
  try {
    return JSON.parse(fs.readFileSync(STATE_FILE, 'utf8'));
  } catch {
    return { counters: {} };
  }
}

function saveState(state) {
  try {
    fs.writeFileSync(STATE_FILE, JSON.stringify(state, null, 2));
  } catch (err) {
    console.warn(`Could not write state file: ${err.message}`);
  }
}

// ---------------------------------------------------------------- supabase persistence (plain REST, no libraries)

function headers() {
  return {
    'Content-Type': 'application/json',
    apikey: SUPABASE_KEY,
    Authorization: `Bearer ${SUPABASE_KEY}`,
    Prefer: 'return=minimal',
  };
}

async function sbRequest(method, path, query, body) {
  const url = `${SUPABASE_URL}/rest/v1/${path}${query ? `?${query}` : ''}`;
  const res = await fetch(url, {
    method,
    headers: headers(),
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`Supabase ${method} ${path} failed (HTTP ${res.status}): ${text.slice(0, 200)}`);
  }
  if (method === 'GET') return res.json();
  return null;
}

async function getDeviceRow(mac) {
  const rows = await sbRequest(
    'GET',
    'livebox_devices',
    `select=total_rx_bytes,total_tx_bytes&mac=eq.${encodeURIComponent(mac)}&limit=1`
  );
  return Array.isArray(rows) && rows.length > 0 ? rows[0] : null;
}

async function insertDevice(dev, rx, tx, nowIso) {
  await sbRequest('POST', 'livebox_devices', '', {
    mac: dev.mac,
    name: dev.name,
    active: dev.active,
    ip_address: dev.ip,
    connection_type: dev.type,
    total_rx_bytes: rx,
    total_tx_bytes: tx,
    last_seen: dev.active ? nowIso : null,
  });
}

async function updateDevice(dev, rx, tx, nowIso) {
  const patch = {
    name: dev.name,
    active: dev.active,
    ip_address: dev.ip,
    connection_type: dev.type,
    total_rx_bytes: rx,
    total_tx_bytes: tx,
    updated_at: nowIso,
  };
  if (dev.active) patch.last_seen = nowIso;
  await sbRequest(
    'PATCH',
    'livebox_devices',
    `mac=eq.${encodeURIComponent(dev.mac)}`,
    patch
  );
}

async function insertTraffic(dev, rx, tx, deltaRx, deltaTx, nowIso) {
  await sbRequest('POST', 'livebox_traffic', '', {
    mac: dev.mac,
    collected_at: nowIso,
    rx_bytes: rx,
    tx_bytes: tx,
    delta_rx_bytes: deltaRx,
    delta_tx_bytes: deltaTx,
    active: dev.active,
  });
}

async function upsertDevices(devices, state, logTraffic, nowIso) {
  for (const dev of devices) {
    const existing = await getDeviceRow(dev.mac);

    // Counters can reset when the Livebox reboots; keep the running maximum
    // so total GB never goes backwards.
    const rx = Math.max(dev.rx, existing ? existing.total_rx_bytes || 0 : 0);
    const tx = Math.max(dev.tx, existing ? existing.total_tx_bytes || 0 : 0);

    if (!existing) {
      await insertDevice(dev, rx, tx, nowIso);
    } else {
      await updateDevice(dev, rx, tx, nowIso);
    }

    if (logTraffic) {
      const prev = state.counters[dev.mac] || { rx: 0, tx: 0 };
      const deltaRx = Math.max(0, rx - prev.rx);
      const deltaTx = Math.max(0, tx - prev.tx);
      state.counters[dev.mac] = { rx, tx };
      await insertTraffic(dev, rx, tx, deltaRx, deltaTx, nowIso);
    }
  }
}

// ---------------------------------------------------------------- main loop

let cycle = 0;

async function pollOnce() {
  cycle += 1;
  const devicesData = await liveboxCall('Devices', 'get', {});
  const devices = extractDevices(devicesData);
  if (devices.length === 0) {
    console.log(`[cycle ${cycle}] no devices returned by the Livebox`);
    return;
  }

  const state = loadState();
  const nowIso = new Date().toISOString();
  const logTraffic = cycle % TRAFFIC_LOG_EVERY === 0;

  await upsertDevices(devices, state, logTraffic, nowIso);
  saveState(state);

  const active = devices.filter((d) => d.active).length;
  const tag = logTraffic ? ', traffic logged' : '';
  console.log(`[cycle ${cycle}] ${devices.length} devices (${active} active)${tag}`);
}

async function main() {
  await liveboxLogin();
  await pollOnce(); // first poll immediately, then on an interval
  setInterval(() => {
    pollOnce().catch((err) => console.error(`Poll failed: ${err.message}`));
  }, POLL_INTERVAL * 1000);
}

main().catch((err) => {
  console.error(`Startup failed: ${err.message}`);
  process.exit(1);
});
