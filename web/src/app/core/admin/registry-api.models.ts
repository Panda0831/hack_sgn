export type RegistryStatus = 'PENDING' | 'ACTIVE' | 'REJECTED' | 'SUSPENDED';
export type DocumentType =
  | 'IDENTITY_CARD'
  | 'PATENTE'
  | 'PURPLE_CARD'
  | 'INSPECTION'
  | 'CONFORMITY'
  | 'INSURANCE'
  | 'REGISTRATION_CARD'
  | 'VIGNETTE'
  | 'DRIVER_LICENSE'
  | 'PROVISIONAL_LICENSE_1'
  | 'PROVISIONAL_LICENSE_2'
  | 'CAPACITY_CERTIFICATE'
  | 'OPERATING_AUTHORIZATION'
  | 'OPERATING_PERMIT'
  | 'OTHER';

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
  cin: string;
  address: string;
  photo_available: boolean;
}

export interface DriverProfile {
  id: string;
  user_id: string;
  status: RegistryStatus;
  first_name: string;
  last_name: string;
  phone: string;
  cin: string;
  address: string;
  photo_available: boolean;
  is_compliant: boolean;
  compliance_reasons: string[];
}

export interface Vehicle {
  id: string;
  registration_number: string;
  type: 'TUK_TUK' | 'CYCLO_POUSSE';
  owner_id: string;
  status: RegistryStatus;
  is_compliant: boolean | null;
  declared_zone: string;
  photo_available: boolean;
  compliance_reasons: string[];
}

export interface RegistryDocument {
  id: string;
  vehicle_id: string | null;
  driver_id: string | null;
  owner_id: string | null;
  type: DocumentType;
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

export interface PublicQRVerification {
  subject_type: 'VEHICLE' | 'DRIVER';
  valid: boolean;
  status: 'VALID' | 'REVOKED' | 'INACTIVE' | 'INVALID';
  name: string | null;
  photo_url: string | null;
  registration_number: string | null;
  vehicle_type: 'TUK_TUK' | 'CYCLO_POUSSE' | null;
  is_compliant: boolean | null;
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

export type OfficialDocumentType = 'CAPACITY_CERTIFICATE' | 'OPERATING_AUTHORIZATION';

export interface AuthorityReport {
  id: string;
  reporter_id: string;
  target_type: 'VEHICLE' | 'DRIVER' | 'OWNER' | 'DOCUMENT' | 'ASSIGNMENT';
  target_id: string;
  inspection_id: string | null;
  context_vehicle_id: string | null;
  context_driver_id: string | null;
  observed_at: string;
  reason_code: string;
  description: string;
  location: { type: 'Point'; coordinates: [number, number] };
  fraud_analysis_status: 'PENDING' | 'RUNNING' | 'READY' | 'UNAVAILABLE' | 'FAILED';
  fraud_severity: 'NONE' | 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL';
  fraud_analysis: {
    run_id?: string;
    answer?: string;
    sources?: Array<Record<string, unknown>>;
    limitations?: string[];
    findings?: Array<{
      code: string;
      severity: 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL';
      title: string;
      detail: string;
    }>;
  };
  contact_details: {
    driver: { name: string; phone: string } | null;
    owner: { name: string; phone: string } | null;
  } | null;
  status: 'SUBMITTED' | 'IN_REVIEW' | 'CONFIRMED' | 'CLASSIFIED';
  assigned_to_id: string | null;
  decision: 'CONFIRM' | 'CLASSIFY' | '';
  decision_reason: string;
  decided_by_id: string | null;
  decided_at: string | null;
  evidence_count: number;
  created_at: string;
  updated_at: string;
}

export interface AuthorityReportEvidenceMetadata {
  id: string;
  created_at: string;
}
