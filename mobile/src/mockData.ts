import { Driver, ScanVerification, Vehicle } from './domain';

export const mockVehicle: Vehicle = {
  id: 'veh-demo-042',
  code: 'FT1-VH-042',
  type: 'Tuk-tuk',
  color: 'Vert forêt',
  plate: 'TMM-501',
  zone: 'Toamasina I',
  status: 'ACTIVE',
  isCompliant: true,
};

export const mockDriver: Driver = {
  id: 'drv-demo-018',
  displayName: 'Rado M.',
  cardNumber: 'CD-018-501',
  certificate: 'Valide',
  status: 'ACTIVE',
};

export const mockVerificationByVerdict: Record<ScanVerification['result'], ScanVerification> = {
  COMPLIANT: {
    result: 'COMPLIANT',
    source: 'demo',
    checkedAt: '2026-12-04T07:55:00Z',
    reasonCodes: [],
    assignmentStatus: 'VALID',
  },
  NON_COMPLIANT: {
    result: 'NON_COMPLIANT',
    source: 'demo',
    checkedAt: '2026-12-04T07:55:00Z',
    reasonCodes: ['VEHICLE_NOT_COMPLIANT', 'ASSIGNMENT_EXPIRED'],
    assignmentStatus: 'INVALID',
  },
  UNKNOWN: {
    result: 'UNKNOWN',
    source: 'demo',
    checkedAt: '2026-12-04T07:55:00Z',
    reasonCodes: ['COMPLIANCE_UNKNOWN'],
    assignmentStatus: 'UNKNOWN',
  },
};

// Fixtures synthétiques : aucune donnée réelle ni information personnelle complète.
