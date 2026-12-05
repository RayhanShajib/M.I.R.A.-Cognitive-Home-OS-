import { DatabaseSync } from 'node:sqlite';

export const db = new DatabaseSync('cognitive_home.db');

db.exec(`
  CREATE TABLE IF NOT EXISTS hardware_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    room TEXT NOT NULL,
    occupied INTEGER NOT NULL,
    visit_count INTEGER NOT NULL,
    temperature_c REAL NOT NULL,
    light_pct REAL NOT NULL,
    lighting_on INTEGER NOT NULL,
    hvac_relay_on INTEGER NOT NULL,
    hvac_mode TEXT NOT NULL,
    predicted_habit TEXT NOT NULL,
    confidence_pct REAL NOT NULL,
    emergency INTEGER NOT NULL,
    emergency_type TEXT NOT NULL,
    xai_reason TEXT NOT NULL,
    created_at TEXT NOT NULL
  );
`);