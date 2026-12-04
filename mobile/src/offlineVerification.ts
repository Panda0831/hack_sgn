import * as Crypto from 'expo-crypto';
import { hashes, verifyAsync } from '@noble/ed25519';
import type { ScanVerification, VerificationVerdict } from './domain';
import type { SyncSnapshot } from './policeService';

hashes.sha512Async = async (message) => {
  const input = new Uint8Array(message.length);
  input.set(message);
  return new Uint8Array(await Crypto.digest(Crypto.CryptoDigestAlgorithm.SHA512, input));
};

type QrPayload = { v: number; jti: string; sub: string; typ: 'VEHICLE' | 'DRIVER'; iat: string; kid: string };
type LocalVehicle = SyncSnapshot['vehicles'][number];
type LocalDriver = SyncSnapshot['drivers'][number];

function decodeBase64Url(value: string) {
  const alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_';
  const normalized = value.replace(/=+$/, '');
  const bytes: number[] = [];
  let buffer = 0;
  let bits = 0;
  for (const character of normalized) {
    const digit = alphabet.indexOf(character);
    if (digit < 0) throw new Error('INVALID_TOKEN');
    buffer = (buffer << 6) | digit;
    bits += 6;
    if (bits >= 8) {
      bits -= 8;
      bytes.push((buffer >> bits) & 0xff);
    }
  }
  return new Uint8Array(bytes);
}

function decodeText(bytes: Uint8Array) {
  return new TextDecoder().decode(bytes);
}

function parseToken(token: string) {
  if (token.length > 4096) throw new Error('INVALID_TOKEN');
  const [version, payload, signature, extra] = token.split('.');
  if (version !== 'v1' || !payload || !signature || extra !== undefined) throw new Error('INVALID_TOKEN');
  let parsed: unknown;
  try {
    parsed = JSON.parse(decodeText(decodeBase64Url(payload)));
  } catch {
    throw new Error('INVALID_TOKEN');
  }
  if (!parsed || typeof parsed !== 'object') throw new Error('INVALID_TOKEN');
  const value = parsed as Partial<QrPayload>;
  if (value.v !== 1 || !value.jti || !value.sub || !value.kid || !value.iat || !['VEHICLE', 'DRIVER'].includes(value.typ ?? '')) {
    throw new Error('INVALID_TOKEN');
  }
  if (!Number.isFinite(Date.parse(value.iat))) throw new Error('INVALID_TOKEN');
  return { payload: value as QrPayload, payloadPart: payload, signature: decodeBase64Url(signature) };
}

async function verifyOne(token: string, expectedType: QrPayload['typ'], snapshot: SyncSnapshot) {
  const parsed = parseToken(token);
  if (parsed.payload.typ !== expectedType) throw new Error('WRONG_SUBJECT_TYPE');
  const key = snapshot.public_keys.find((item) => item.kid === parsed.payload.kid);
  if (!key) throw new Error('UNKNOWN_KEY');
  const message = new TextEncoder().encode(`v1.${parsed.payloadPart}`);
  const valid = await verifyAsync(parsed.signature, message, decodeBase64Url(key.key));
  if (!valid) throw new Error('INVALID_SIGNATURE');
  if (snapshot.revoked_qr_ids.includes(parsed.payload.jti)) throw new Error('REVOKED_QR');
  return parsed.payload;
}

function activeAssignment(snapshot: SyncSnapshot, vehicleId: string, driverId: string) {
  const now = Date.now();
  return snapshot.assignments.some((assignment) =>
    assignment.vehicle_id === vehicleId &&
    assignment.driver_id === driverId &&
    Date.parse(assignment.starts_at) <= now &&
    (!assignment.ends_at || Date.parse(assignment.ends_at) > now),
  );
}

export async function verifyOfflinePair(vehicleToken: string, driverToken: string, snapshot: SyncSnapshot): Promise<{
  vehicle: LocalVehicle;
  driver: LocalDriver;
  verification: ScanVerification;
}> {
  const vehiclePayload = await verifyOne(vehicleToken, 'VEHICLE', snapshot);
  const driverPayload = await verifyOne(driverToken, 'DRIVER', snapshot);
  const vehicle = snapshot.vehicles.find((item) => item.id === vehiclePayload.sub);
  const driver = snapshot.drivers.find((item) => item.id === driverPayload.sub);
  if (!vehicle || !driver) throw new Error('UNKNOWN_QR');

  const stale = Date.now() - Date.parse(snapshot.snapshot_at) > snapshot.max_age_seconds * 1000;
  const reasons: string[] = [];
  if (vehicle.status !== 'ACTIVE') reasons.push('VEHICLE_INACTIVE');
  if (driver.status !== 'ACTIVE') reasons.push('DRIVER_INACTIVE');
  if (vehicle.is_compliant === false) reasons.push('VEHICLE_NOT_COMPLIANT');
  if (vehicle.is_compliant == null) reasons.push('COMPLIANCE_UNKNOWN');
  if (!activeAssignment(snapshot, vehicle.id, driver.id)) reasons.push('ASSIGNMENT_INVALID');
  if (stale) reasons.push('CACHE_STALE');

  const result: VerificationVerdict = stale || vehicle.is_compliant == null
    ? 'UNKNOWN'
    : reasons.length > 0 ? 'NON_COMPLIANT' : 'COMPLIANT';
  return {
    vehicle,
    driver,
    verification: {
      result,
      source: 'offline_cache',
      checkedAt: new Date().toISOString(),
      lastSyncAt: snapshot.snapshot_at,
      cacheStale: stale,
      reasonCodes: reasons,
      assignmentStatus: activeAssignment(snapshot, vehicle.id, driver.id) ? 'VALID' : 'INVALID',
    },
  };
}
