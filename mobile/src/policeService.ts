import { requestControlAgentJson } from './authService';
import type { QueuedReport, ReportEvidenceFile } from './domain';

export type Paginated<T> = {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
};

export type QRVerification = {
  result: 'COMPLIANT' | 'NON_COMPLIANT' | 'UNKNOWN';
  vehicle_id: string | null;
  driver_id: string | null;
  reason_codes: string[];
  checked_at: string;
};

export type FraudFinding = {
  code: string;
  severity: 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL';
  title: string;
  detail: string;
};

export type FraudAnalysis = {
  id: string | null;
  status: 'SUCCEEDED' | 'FAILED' | 'RUNNING' | 'QUEUED' | 'UNAVAILABLE';
  answer: string | null;
  severity: 'NONE' | 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL';
  findings: FraudFinding[];
  sources: Array<Record<string, unknown>>;
  limitations: string[];
};

export type Inspection = {
  id: string;
  client_id: string;
  vehicle_id: string | null;
  driver_id: string | null;
  inspected_at: string;
  location: { type: 'Point'; coordinates: [number, number] };
  result: 'COMPLIANT' | 'NON_COMPLIANT' | 'UNKNOWN';
  reason_codes: string[];
};

export type SyncSnapshot = {
  snapshot_at: string;
  vehicles: Array<{ id: string; registration_number: string; type: string; owner_id: string; status: string; is_compliant: boolean | null }>;
  drivers: Array<{ id: string; user_id: string; status: string }>;
  assignments: Array<{ id: string; vehicle_id: string; driver_id: string; starts_at: string; ends_at: string | null }>;
  revoked_qr_ids: string[];
  public_keys: Array<{ kid: string; key: string }>;
  max_age_seconds: number;
};

export type TrafficCount = {
  id: string;
  started_at: string;
  duration_minutes: 5 | 10 | 15 | null;
  tuk_count: number;
  cyclo_count: number;
  traffic_level: TrafficLevel | '';
  note: string;
  zone: string;
  location: { type: 'Point'; coordinates: [number, number] };
};

export type TrafficLevel = 'FLUID' | 'NORMAL' | 'DENSE' | 'BLOCKED';

export type NotificationItem = {
  id: string;
  type: string;
  message: string;
  reference_id: string | null;
  created_at: string;
  read_at: string | null;
};

function withQuery(path: string, params: Record<string, string | number | boolean | undefined>) {
  const query = Object.entries(params)
    .filter(([, value]) => value !== undefined)
    .map(([key, value]) => `${encodeURIComponent(key)}=${encodeURIComponent(String(value))}`)
    .join('&');
  return query ? `${path}?${query}` : path;
}

export async function verifyQR(vehicleToken: string, driverToken: string) {
  return requestControlAgentJson<QRVerification>('qr/verify/', {
    method: 'POST',
    body: JSON.stringify({ vehicle_token: vehicleToken.trim(), driver_token: driverToken.trim() }),
  });
}

export async function analyzeFraud(payload: {
  vehicle_token: string;
  driver_token: string;
  observed_at: string;
  longitude?: number;
  latitude?: number;
}) {
  return requestControlAgentJson<FraudAnalysis>('ai/fraud/', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function createInspection(payload: {
  client_id: string;
  vehicle_token: string;
  driver_token: string;
  inspected_at: string;
  location: { type: 'Point'; coordinates: [number, number] };
}) {
  return requestControlAgentJson<Inspection>('inspections/', { method: 'POST', body: JSON.stringify(payload) });
}

export async function listInspections(page = 1, pageSize = 20) {
  return requestControlAgentJson<Paginated<Inspection>>(withQuery('inspections/', { page, page_size: pageSize }));
}

export async function getInspection(id: string) {
  return requestControlAgentJson<Inspection>(`inspections/${id}/`);
}

export async function pullSyncSnapshot() {
  return requestControlAgentJson<SyncSnapshot>('sync/pull/');
}

export type ReportPushResult = {
  client_id: string | null;
  status: 'ACCEPTED' | 'DUPLICATE' | 'CONFLICT' | 'REJECTED';
  report_id: string | null;
  reason_code: string | null;
};

export async function pushAuthorityReport(report: QueuedReport) {
  const payload = {
    client_id: report.client_id,
    target_type: report.target_type,
    target_id: report.target_id,
    reason_code: report.reason_code,
    description: report.description,
    location: report.location,
    inspection_id: report.inspection_id,
    context_vehicle_id: report.context_vehicle_id,
    context_driver_id: report.context_driver_id,
    observed_at: report.observed_at,
    fraud_run_id: report.fraud_run_id,
  };
  const response = await requestControlAgentJson<{ report_results: ReportPushResult[] }>(
    'sync/push/',
    { method: 'POST', body: JSON.stringify({ reports: [payload] }) },
  );
  return response.report_results[0];
}

export async function uploadAuthorityReportEvidence(reportId: string, files: ReportEvidenceFile[]) {
  if (!files.length) return;
  const form = new FormData();
  for (const file of files) {
    form.append('files', { uri: file.uri, name: file.name, type: file.type } as unknown as Blob);
  }
  await requestControlAgentJson(`authority-reports/${reportId}/evidence/`, {
    method: 'POST',
    body: form,
  });
}

export async function createTrafficCount(payload: {
  started_at: string;
  traffic_level: TrafficLevel;
  note?: string;
  zone?: string;
  location: { type: 'Point'; coordinates: [number, number] };
}) {
  return requestControlAgentJson<TrafficCount>('traffic-counts/', { method: 'POST', body: JSON.stringify(payload) });
}

export async function listTrafficCounts(page = 1, pageSize = 20) {
  return requestControlAgentJson<Paginated<TrafficCount>>(withQuery('traffic-counts/', { page, page_size: pageSize }));
}

export async function listNotifications(page = 1, pageSize = 20, unread?: boolean) {
  return requestControlAgentJson<Paginated<NotificationItem>>(withQuery('notifications/', { page, page_size: pageSize, unread }));
}

export async function getUnreadNotificationCount() {
  return requestControlAgentJson<{ count: number }>('notifications/unread-count/');
}

export async function markNotificationRead(id: string) {
  return requestControlAgentJson<NotificationItem>(`notifications/${id}/read/`, { method: 'POST' });
}

export async function markAllNotificationsRead() {
  return requestControlAgentJson<{ updated_count: number }>('notifications/read-all/', { method: 'POST' });
}
