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
  assignmentStatus?: 'VALID' | 'INVALID' | 'UNKNOWN';
};

export type Vehicle = {
  id: string;
  code: string;
  type: 'Tuk-tuk' | 'Cyclo-pousse';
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
  syncState: 'pending' | 'accepted' | 'demo_accepted';
  syncError?: string;
};

export type Screen =
  | 'home'
  | 'traffic'
  | 'notifications'
  | 'inspectionHistory'
  | 'scanVehicle'
  | 'scanDriver'
  | 'result'
  | 'newControl'
  | 'queue'
  | 'controlDetail';
