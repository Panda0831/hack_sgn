import * as SQLite from 'expo-sqlite';
import type { AgentAccount } from './authService';
import type { QueuedControl, QueuedReport } from './domain';
import type { SyncSnapshot } from './policeService';

const databasePromise = SQLite.openDatabaseAsync('mobi501-field.db').then(async (database) => {
  await database.execAsync(`
    PRAGMA journal_mode = WAL;
    CREATE TABLE IF NOT EXISTS sync_snapshots (
      agent_id TEXT PRIMARY KEY NOT NULL,
      snapshot_json TEXT NOT NULL,
      saved_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS queued_controls (
      id TEXT PRIMARY KEY NOT NULL,
      agent_id TEXT NOT NULL,
      control_json TEXT NOT NULL,
      updated_at TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS queued_controls_agent_idx ON queued_controls(agent_id);
    CREATE TABLE IF NOT EXISTS queued_reports (
      id TEXT PRIMARY KEY NOT NULL,
      agent_id TEXT NOT NULL,
      report_json TEXT NOT NULL,
      updated_at TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS queued_reports_agent_idx ON queued_reports(agent_id);
  `);
  return database;
});

export async function saveSyncSnapshot(agent: AgentAccount, snapshot: SyncSnapshot) {
  const database = await databasePromise;
  await database.runAsync(
    `INSERT INTO sync_snapshots (agent_id, snapshot_json, saved_at)
     VALUES (?, ?, ?)
     ON CONFLICT(agent_id) DO UPDATE SET snapshot_json = excluded.snapshot_json, saved_at = excluded.saved_at`,
    agent.id,
    JSON.stringify(snapshot),
    new Date().toISOString(),
  );
}
export async function loadSyncSnapshot(agent: AgentAccount): Promise<SyncSnapshot | null> {
  const database = await databasePromise;
  const row = await database.getFirstAsync<{ snapshot_json: string }>(
    'SELECT snapshot_json FROM sync_snapshots WHERE agent_id = ?',
    agent.id,
  );
  if (!row) return null;
  try {
    return JSON.parse(row.snapshot_json) as SyncSnapshot;
  } catch {
    await database.runAsync('DELETE FROM sync_snapshots WHERE agent_id = ?', agent.id);
    return null;
  }
}

export async function saveQueuedControl(agent: AgentAccount, control: QueuedControl) {
  const database = await databasePromise;
  await database.runAsync(
    `INSERT INTO queued_controls (id, agent_id, control_json, updated_at)
     VALUES (?, ?, ?, ?)
     ON CONFLICT(id) DO UPDATE SET control_json = excluded.control_json, updated_at = excluded.updated_at`,
    control.id,
    agent.id,
    JSON.stringify(control),
    new Date().toISOString(),
  );
}

export async function loadQueuedControls(agent: AgentAccount): Promise<QueuedControl[]> {
  const database = await databasePromise;
  const rows = await database.getAllAsync<{ control_json: string }>(
    'SELECT control_json FROM queued_controls WHERE agent_id = ? ORDER BY updated_at DESC',
    agent.id,
  );
  return rows.flatMap(({ control_json }) => {
    try {
      return [JSON.parse(control_json) as QueuedControl];
    } catch {
      return [];
    }
  });
}

export async function saveQueuedReport(agent: AgentAccount, report: QueuedReport) {
  const database = await databasePromise;
  await database.runAsync(
    `INSERT INTO queued_reports (id, agent_id, report_json, updated_at)
     VALUES (?, ?, ?, ?)
     ON CONFLICT(id) DO UPDATE SET report_json = excluded.report_json, updated_at = excluded.updated_at`,
    report.client_id,
    agent.id,
    JSON.stringify(report),
    new Date().toISOString(),
  );
}

export async function loadQueuedReports(agent: AgentAccount): Promise<QueuedReport[]> {
  const database = await databasePromise;
  const rows = await database.getAllAsync<{ report_json: string }>(
    'SELECT report_json FROM queued_reports WHERE agent_id = ? ORDER BY updated_at DESC',
    agent.id,
  );
  return rows.flatMap(({ report_json }) => {
    try {
      return [JSON.parse(report_json) as QueuedReport];
    } catch {
      return [];
    }
  });
}
