export type InfractionCode = 'sans_autorisation' | 'surcharge' | 'document_absent';

export type VerificationVerdict = 'COMPLIANT' | 'NON_COMPLIANT' | 'UNKNOWN';

export type VerificationSource = 'server' | 'offline_cache' | 'demo';

export type ScanVerification = {
  result: VerificationVerdict;
  source: VerificationSource;
  checkedAt: string;
  lastSyncAt?: string;
  cacheStale?: boolean;
  reasonCodes: string[];
};

export type Vehicle = {
  id: string;
  code: string;
  type: 'Tuk-tuk' | 'Cyclo-pousse' | 'À identifier';
  color: string;
  plate: string;
  zone: string;
  status?: 'ACTIVE' | 'SUSPENDED';
  isCompliant?: boolean | null;
  qrToken?: string;
};

export type Driver = {
  id: string;
  displayName: string;
  cardNumber: string;
  certificate: 'Valide' | 'À renouveler' | 'Suspendu';
  status?: 'ACTIVE' | 'SUSPENDED';
  photoUrl?: string;
  qrToken?: string;
};

export type ControlDraft = {
  vehicle: Vehicle;
  driver: Driver;
  infractions: InfractionCode[];
  note: string;
  location?: { longitude: number; latitude: number };
};

export type QueuedControl = ControlDraft & {
  id: string;
  createdAt: string;
  syncState: 'pending' | 'accepted';
  syncError?: string;
};

export type ReportTargetType = 'VEHICLE' | 'DRIVER';
export type ReportReasonCode = 'DOCUMENT' | 'IDENTITY' | 'ASSOCIATION' | 'QR' | 'FALSIFICATION' | 'DUPLICATE' | 'OTHER';

export type ReportEvidenceFile = { uri: string; name: string; type: string };

export type QueuedReport = {
  client_id: string;
  target_type: ReportTargetType;
  target_id: string;
  reason_code: ReportReasonCode;
  description: string;
  location: { type: 'Point'; coordinates: [number, number] };
  inspection_id: string | null;
  context_vehicle_id?: string | null;
  context_driver_id?: string | null;
  observed_at?: string;
  fraud_run_id?: string | null;
  evidence: ReportEvidenceFile[];
  report_id?: string;
  syncState: 'pending' | 'accepted';
  evidenceSyncState: 'pending' | 'accepted';
  syncError?: string;
  createdAt: string;
};

export type Screen =
  | 'home'
  | 'notifications'
  | 'inspectionHistory'
  | 'scanVehicle'
  | 'vehicleScanConfirmation'
  | 'scanDriver'
  | 'result'
  | 'newControl'
  | 'newReport'
  | 'queue'
  | 'controlDetail'
  | 'traffic';
