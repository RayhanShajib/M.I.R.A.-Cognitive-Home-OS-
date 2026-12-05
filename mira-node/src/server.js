import http from 'node:http';
import fs from 'node:fs';
import { db } from './db.js';

const PORT = 8000;

function readBody(req) {
  return new Promise((resolve, reject) => {
    let data = '';
    req.on('data', (chunk) => (data += chunk));
    req.on('end', () => {
      try {
        resolve(data.trim() ? JSON.parse(data) : {});
      } catch {
        reject(new Error('Invalid JSON'));
      }
    });
    req.on('error', reject);
  });
}

function sendJson(res, status, payload) {
  res.writeHead(status, {
    'Content-Type': 'application/json',
    'Access-Control-Allow-Origin': '*'
  });
  res.end(JSON.stringify(payload, null, 2));
}

const server = http.createServer(async (req, res) => {
  const url = new URL(req.url, `http://localhost:${PORT}`);

  try {
    // Serve the Real-Time Dashboard
    if (req.method === 'GET' && (url.pathname === '/' || url.pathname === '/dashboard')) {
      const html = fs.readFileSync(new URL('../public/dashboard.html', import.meta.url), 'utf8');
      res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
      return res.end(html);
    }

    // 1. Pico W posts hardware telemetry here
    if (req.method === 'POST' && url.pathname === '/api/hardware') {
      const b = await readBody(req);
      const now = new Date().toISOString();

      db.prepare(`
        INSERT INTO hardware_logs (
          room, occupied, visit_count, temperature_c, light_pct,
          lighting_on, hvac_relay_on, hvac_mode, predicted_habit,
          confidence_pct, emergency, emergency_type, xai_reason, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
      `).run(
        b.room || 'study',
        b.occupied ? 1 : 0,
        Number(b.visit_count ?? 0),
        Number(b.temperature_c ?? 0),
        Number(b.light_pct ?? 0),
        b.lighting_on ? 1 : 0,
        b.hvac_relay_on ? 1 : 0,
        b.hvac_mode || 'ECO_OFF',
        b.predicted_habit || 'NONE',
        Number(b.confidence_pct ?? 0),
        b.emergency ? 1 : 0,
        b.emergency_type || 'NONE',
        b.xai_reason || '',
        now
      );

      console.log(
        `[${new Date().toLocaleTimeString()}] [SAVED TO SQL] Occ:${b.occupied} | Temp:${b.temperature_c}C | Light:${b.light_pct}% | LED:${b.lighting_on ? 'ON' : 'OFF'} | Relay:${b.hvac_mode} | Habit:${b.predicted_habit}`
      );

      return sendJson(res, 201, { ok: true, saved_at: now });
    }

    // 2. Fetch all hardware logs from SQLite
    if (req.method === 'GET' && url.pathname === '/api/hardware') {
      const limit = Math.min(Number(url.searchParams.get('limit')) || 50, 500);
      const rows = db.prepare('SELECT * FROM hardware_logs ORDER BY id DESC LIMIT ?').all(limit);

      const formatted = rows.map((r) => ({
        id: r.id,
        room: r.room,
        occupied: Boolean(r.occupied),
        visit_count: r.visit_count,
        temperature_c: r.temperature_c,
        light_pct: r.light_pct,
        lighting_on: Boolean(r.lighting_on),
        hvac_relay_on: Boolean(r.hvac_relay_on),
        hvac_mode: r.hvac_mode,
        predicted_habit: r.predicted_habit,
        confidence_pct: r.confidence_pct,
        emergency: Boolean(r.emergency),
        emergency_type: r.emergency_type,
        xai_reason: r.xai_reason,
        created_at: r.created_at
      }));

      return sendJson(res, 200, {
        total_records: formatted.length,
        latest: formatted[0] || null,
        history: formatted
      });
    }

    sendJson(res, 404, { error: 'Not found' });
  } catch (err) {
    console.error('Server error:', err.message);
    sendJson(res, 500, { error: err.message });
  }
});

server.listen(PORT, '0.0.0.0', () => {
  console.log(`Server running on http://0.0.0.0:${PORT}`);
  console.log(`-> Dashboard: http://localhost:${PORT}/dashboard`);
  console.log(`-> Local API: http://localhost:${PORT}/api/hardware`);
  console.log(`-> Wi-Fi API: http://172.20.10.2:${PORT}/api/hardware\n`);
});