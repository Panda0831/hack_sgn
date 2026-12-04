import { requestControlAgentJson } from './authService';
import { ScanVerification } from './domain';

const syncCacheKey = 'mobi501.control.sync.v1';

type SyncVehicle = {
  id: string;
  registration_number: string;
  type: string;
  owner_id: string;
  status: string;
  is_compliant: boolean | null;
};

type SyncDriver = {
  id: string;
  user_id: string;
  status: string;
};

type SyncAssignment = {
  id: string;
  vehicle_id: string;
  driver_id: string;
  starts_at: string;
  ends_at: string | null;
};

type SyncSnapshot = {
  snapshot_at: string;
  vehicles: SyncVehicle[];
  drivers: SyncDriver[];
  assignments: SyncAssignment[];
  revoked_qr_ids: string[];
  public_keys: { kid: string; key: string }[];
  max_age_seconds: number;
};

type VerifyResult = {
  result: ScanVerification['result'];
  vehicle_id: string | null;
  driver_id: string | null;
  reason_codes: string[];
  checked_at: string;
};

export async function pullAndCacheSyncSnapshot(): Promise<SyncSnapshot> {
  const snapshot = await requestControlAgentJson<SyncSnapshot>('sync/pull/');
  await import('expo-secure-store').then(({ setItemAsync }) =>
    setItemAsync(syncCacheKey, JSON.stringify(snapshot)),
  );
  return snapshot;
}

export async function getCachedSyncSnapshot(): Promise<SyncSnapshot | null> {
  const { getItemAsync } = await import('expo-secure-store');
  const cached = await getItemAsync(syncCacheKey);
  if (!cached) return null;
  try {
    return JSON.parse(cached) as SyncSnapshot;
  } catch {
    return null;
  }
}

export async function verifyQrTokens(
  vehicleToken: string,
  driverToken: string,
): Promise<ScanVerification> {
  try {
    const result = await requestControlAgentJson<VerifyResult>('qr/verify/', {
      method: 'POST',
      body: JSON.stringify({
        vehicle_token: vehicleToken,
        driver_token: driverToken,
      }),
    });
    return {
      result: result.result,
      source: 'server',
      checkedAt: result.checked_at,
      reasonCodes: result.reason_codes,
      assignmentStatus: result.reason_codes.some((code) =>
        code.includes('ASSIGNMENT') || code === 'RECORD_NOT_FOUND',
      ) ? 'INVALID' : result.result === 'COMPLIANT' ? 'VALID' : 'UNKNOWN',
    };
  } catch (error) {
    const snapshot = await getCachedSyncSnapshot();
    if (snapshot) {
      const offline = verifyAgainstSnapshot(snapshot, vehicleToken, driverToken);
      if (offline) return offline;
    }
    throw error;
  }
}

function decodeTokenSubject(token: string): { jti: string; sub: string; typ: string; kid: string } | null {
  try {
    const payloadPart = token.split('.')[1];
    if (!payloadPart) return null;
    const normalized = payloadPart.replace(/-/g, '+').replace(/_/g, '/');
    const payload = JSON.parse(
      globalThis.atob(normalized + '='.repeat((4 - normalized.length % 4) % 4)),
    ) as { jti?: string; sub?: string; typ?: string; kid?: string };
    if (!payload.jti || !payload.sub || !payload.typ || !payload.kid) return null;
    return { jti: payload.jti, sub: payload.sub, typ: payload.typ, kid: payload.kid };
  } catch {
    return null;
  }
}

function verifyAgainstSnapshot(
  snapshot: SyncSnapshot,
  vehicleToken: string,
  driverToken: string,
): ScanVerification | null {
  const vehicle = decodeTokenSubject(vehicleToken);
  const driver = decodeTokenSubject(driverToken);
  if (!vehicle || !driver) return null;
  if (vehicle.typ !== 'VEHICLE' || driver.typ !== 'DRIVER') return null;
  if (!snapshot.public_keys.some((key) => key.kid === vehicle.kid || key.kid === driver.kid)) {
    return null;
  }

  const vehicleRecord = snapshot.vehicles.find((item) => item.id === vehicle.sub);
  const driverRecord = snapshot.drivers.find((item) => item.id === driver.sub);
  if (!vehicleRecord || !driverRecord) {
    return {
      result: 'UNKNOWN',
      source: 'offline_cache',
      checkedAt: new Date().toISOString(),
      lastSyncAt: snapshot.snapshot_at,
      cacheStale: Date.now() - Date.parse(snapshot.snapshot_at) > snapshot.max_age_seconds * 1000,
      reasonCodes: ['RECORD_NOT_FOUND'],
      assignmentStatus: 'UNKNOWN',
    };
  }

  const reasons: string[] = [];
  if (snapshot.revoked_qr_ids.includes(vehicle.jti) || snapshot.revoked_qr_ids.includes(driver.jti)) {
    reasons.push('REVOKED_QR');
  }
  if (vehicleRecord.status !== 'ACTIVE') reasons.push('VEHICLE_INACTIVE');
  if (driverRecord.status !== 'ACTIVE') reasons.push('DRIVER_INACTIVE');
  if (vehicleRecord.is_compliant === false) reasons.push('VEHICLE_NOT_COMPLIANT');
  if (vehicleRecord.is_compliant === null) reasons.push('COMPLIANCE_UNKNOWN');

  const now = Date.now();
  const assignment = snapshot.assignments.find((item) =>
    item.vehicle_id === vehicleRecord.id &&
    item.driver_id === driverRecord.id &&
    Date.parse(item.starts_at) <= now &&
    (!item.ends_at || Date.parse(item.ends_at) >= now),
  );
  if (!assignment) reasons.push('ASSIGNMENT_EXPIRED');

  const stale = now - Date.parse(snapshot.snapshot_at) > snapshot.max_age_seconds * 1000;
  return {
    result: reasons.length ? 'NON_COMPLIANT' : 'COMPLIANT',
    source: 'offline_cache',
    checkedAt: new Date().toISOString(),
    lastSyncAt: snapshot.snapshot_at,
    cacheStale: stale,
    reasonCodes: reasons,
    assignmentStatus: assignment ? 'VALID' : 'INVALID',
  };
}
