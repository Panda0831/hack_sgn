export type RegistryStatus = 'PENDING' | 'ACTIVE' | 'REJECTED' | 'SUSPENDED';
export type DocumentType =
  'OPERATING_PERMIT' | 'INSURANCE' | 'REGISTRATION_CARD' | 'DRIVER_LICENSE' | 'OTHER';

export interface RegistryPage<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export interface OwnerProfile {
  id: string;
  user_id: string;
  status: RegistryStatus;
  first_name: string;
  last_name: string;
  phone: string;
}

export interface DriverProfile {
  id: string;
  user_id: string;
  status: RegistryStatus;
  first_name: string;
  last_name: string;
  phone: string;
}

export interface Vehicle {
  id: string;
  registration_number: string;
  type: 'TUK_TUK' | 'CYCLO_POUSSE';
  owner_id: string;
  status: RegistryStatus;
  is_compliant: boolean | null;
}

export interface RegistryDocument {
  id: string;
  vehicle_id: string | null;
  driver_id: string | null;
  type: 'OPERATING_PERMIT' | 'INSURANCE' | 'REGISTRATION_CARD' | 'DRIVER_LICENSE' | 'OTHER';
  expires_on: string;
  status: RegistryStatus;
}

export interface Assignment {
  id: string;
  vehicle_id: string;
  driver_id: string;
  starts_at: string;
  ends_at: string | null;
}

export interface QRCode {
  id: string;
  subject_id: string;
  subject_type: 'VEHICLE' | 'DRIVER';
  token: string;
  issued_at: string;
}

export interface Inspection {
  id: string;
  client_id: string;
  vehicle_id: string | null;
  driver_id: string | null;
  inspected_at: string;
  result: 'COMPLIANT' | 'NON_COMPLIANT' | 'UNKNOWN';
  reason_codes: string[];
}

export interface IssuedDocument {
  id: string;
  reference_number: string;
  document_type: 'CAPACITY_CERTIFICATE' | 'OPERATING_AUTHORIZATION';
  driver_id: string | null;
  vehicle_id: string | null;
  status: string;
  approved_at: string | null;
  issued_at: string | null;
  expires_at: string | null;
  template_version: string;
  is_demo: boolean;
  is_valid: boolean;
  download_available: boolean;
}
