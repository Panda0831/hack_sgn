import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { of } from 'rxjs';
import { vi } from 'vitest';
import { RegistryApiService } from '../../../core/admin/registry-api.service';
import { AuthSessionService } from '../../../core/auth/auth-session.service';
import {
  AuthorityReport,
  IssuedDocument,
  OwnerProfile,
  QRCode,
  Vehicle,
} from '../../../core/admin/registry-api.models';
import { RegistryPage } from './registry-page';

describe('RegistryPage', () => {
  const owners: OwnerProfile[] = Array.from({ length: 25 }, (_, index) => ({
    id: `owner-${index + 1}`,
    user_id: `user-${index + 1}`,
    status: 'PENDING',
    first_name: `Owner${index + 1}`,
    last_name: 'Test',
    phone: `+100000${index + 1}`,
    cin: `CIN-${index + 1}`,
    address: 'Antananarivo',
    photo_available: true,
  }));
  const activeVehicle: Vehicle = {
    id: 'vehicle-qr',
    registration_number: 'TM-501-QR',
    type: 'CYCLO_POUSSE',
    owner_id: 'owner-1',
    status: 'ACTIVE',
    is_compliant: true,
    declared_zone: 'Centre',
    photo_available: true,
    compliance_reasons: [],
  };
  const activeVehicleQr: QRCode = {
    id: 'qr-id',
    subject_id: activeVehicle.id,
    subject_type: 'VEHICLE',
    token: 'v1.payload.signature',
    issued_at: '2026-12-04T10:00:00Z',
  };
  const report: AuthorityReport = {
    id: 'report-1',
    reporter_id: 'police-1',
    target_type: 'VEHICLE',
    target_id: activeVehicle.id,
    inspection_id: null,
    reason_code: 'FALSIFICATION',
    description: 'Le document présenté semble altéré.',
    location: { type: 'Point', coordinates: [47.5, -18.9] },
    status: 'IN_REVIEW',
    assigned_to_id: 'admin-1',
    decision: '',
    decision_reason: '',
    decided_by_id: null,
    decided_at: null,
    evidence_count: 1,
    created_at: '2026-12-04T10:00:00Z',
    updated_at: '2026-12-04T10:00:00Z',
  };
  const officialDocument: IssuedDocument = {
    id: 'issued-1',
    reference_number: 'DEMO-CC-001',
    document_type: 'CAPACITY_CERTIFICATE',
    driver_id: 'driver-1',
    vehicle_id: null,
    status: 'PENDING_GENERATION',
    approved_at: '2026-12-04T10:00:00Z',
    issued_at: null,
    expires_at: null,
    template_version: 'demo-v1',
    is_demo: true,
    is_valid: false,
    download_available: false,
  };
  const api = {
    owners: vi.fn(() => of(owners)),
    drivers: vi.fn(() => of([])),
    vehicles: vi.fn(() => of([] as Vehicle[])),
    documents: vi.fn(() => of([])),
    assignments: vi.fn(() => of([])),
    issuedDocuments: vi.fn(() => of([] as IssuedDocument[])),
    authorityReports: vi.fn(() => of([] as AuthorityReport[])),
    takeAuthorityReport: vi.fn(() => of(report)),
    decideAuthorityReport: vi.fn(() => of({ ...report, status: 'CONFIRMED' as const })),
    issueIssuedDocument: vi.fn(() => of(officialDocument)),
    validateOwner: vi.fn(() => of(owners[0])),
    validateDriver: vi.fn(() => of(null)),
    validateVehicle: vi.fn(() => of(null)),
    validateDocument: vi.fn(() => of(null)),
    issueVehicleQr: vi.fn(() => of(null)),
    issueDriverQr: vi.fn(() => of(null)),
    vehicleQr: vi.fn(() => of(activeVehicleQr)),
    driverQr: vi.fn(() => of(null)),
    revokeQr: vi.fn(() => of(null)),
    owner: vi.fn(() => of(owners[0])),
    driver: vi.fn(() => of(null)),
    vehicle: vi.fn(() => of(activeVehicle)),
    document: vi.fn(() => of(null)),
    assignment: vi.fn(() => of(null)),
    createAssignment: vi.fn(() => of(null)),
    updateAssignment: vi.fn(() => of(null)),
    createDocument: vi.fn(() => of(null)),
  };
  let fixture: ComponentFixture<RegistryPage>;

  async function createPage(role: string): Promise<void> {
    await TestBed.configureTestingModule({
      imports: [RegistryPage],
      providers: [
        provideRouter([]),
        { provide: RegistryApiService, useValue: api },
        { provide: AuthSessionService, useValue: { account: { role } } },
      ],
    }).compileComponents();
    fixture = TestBed.createComponent(RegistryPage);
    fixture.detectChanges();
  }

  it('paginates and filters registry rows', async () => {
    await createPage('ADMIN');
    const element = fixture.nativeElement as HTMLElement;

    expect(element.querySelectorAll('tbody tr')).toHaveLength(20);
    const next = Array.from(element.querySelectorAll('button')).find(
      (button) => button.textContent?.trim() === 'Suivante',
    ) as HTMLButtonElement;
    next.click();
    fixture.detectChanges();
    expect(element.querySelectorAll('tbody tr')).toHaveLength(5);

    const search = element.querySelector('input[type="search"]') as HTMLInputElement;
    search.value = 'Owner24';
    search.dispatchEvent(new Event('input'));
    fixture.detectChanges();
    expect(element.querySelectorAll('tbody tr')).toHaveLength(1);
    expect(element.textContent).toContain('owner-24');
  });

  it('does not expose registry validation to decision makers', async () => {
    await createPage('DECISION_MAKER');
    const content = (fixture.nativeElement as HTMLElement).textContent ?? '';

    expect(content).toContain('Owner1 Test');
    expect(content).not.toContain('Approuver');
    expect(content).not.toContain('Refuser');
  });

  it('exposes registry validation only to admins', async () => {
    await createPage('ADMIN');
    expect((fixture.nativeElement as HTMLElement).textContent).toContain('Approuver');
  });

  it('renders a scannable QR image for an active cyclo-pousse', async () => {
    api.vehicles.mockReturnValueOnce(of([activeVehicle]));
    await createPage('ADMIN');
    const buttons = Array.from((fixture.nativeElement as HTMLElement).querySelectorAll('button'));
    buttons.find((button) => button.textContent?.includes('Véhicules'))?.click();
    fixture.detectChanges();
    Array.from((fixture.nativeElement as HTMLElement).querySelectorAll('button'))
      .find((button) => button.textContent?.trim() === 'Détails')
      ?.click();
    fixture.detectChanges();
    await fixture.whenStable();
    fixture.detectChanges();

    const image = (fixture.nativeElement as HTMLElement).querySelector(
      '.qr-image',
    ) as HTMLImageElement;
    expect(image).toBeTruthy();
    expect(image.src).toMatch(/^data:image\/svg\+xml;charset=utf-8,/);
    expect((fixture.nativeElement as HTMLElement).textContent).toContain('sans donnée personnelle');
  });

  it('requires and submits a reason for the human report decision', async () => {
    api.authorityReports.mockReturnValueOnce(of([report]));
    await createPage('ADMIN');
    Array.from((fixture.nativeElement as HTMLElement).querySelectorAll('button'))
      .find((button) => button.textContent?.includes('Signalements'))
      ?.click();
    fixture.detectChanges();
    expect((fixture.nativeElement as HTMLElement).textContent).toContain(
      'Le document présenté semble altéré.',
    );

    Array.from((fixture.nativeElement as HTMLElement).querySelectorAll('button'))
      .find((button) => button.textContent?.trim() === 'Décider')
      ?.click();
    fixture.detectChanges();
    const reason = (fixture.nativeElement as HTMLElement).querySelector(
      'textarea',
    ) as HTMLTextAreaElement;
    reason.value = 'Contrôle des éléments effectué.';
    reason.dispatchEvent(new Event('input'));
    fixture.detectChanges();
    Array.from((fixture.nativeElement as HTMLElement).querySelectorAll('button'))
      .find((button) => button.textContent?.trim() === 'Confirmer')
      ?.click();
    fixture.detectChanges();

    expect(api.decideAuthorityReport).toHaveBeenCalledWith(
      report.id,
      'CONFIRM',
      'Contrôle des éléments effectué.',
    );
    expect((fixture.nativeElement as HTMLElement).textContent).toContain(
      'Le signalement a été confirmé.',
    );
  });

  it('lists pending official documents and clearly marks a demo specimen', async () => {
    api.issuedDocuments.mockReturnValueOnce(of([officialDocument]));
    await createPage('ADMIN');
    Array.from((fixture.nativeElement as HTMLElement).querySelectorAll('button'))
      .find((button) => button.textContent?.includes('Titres officiels'))
      ?.click();
    fixture.detectChanges();

    const content = (fixture.nativeElement as HTMLElement).textContent ?? '';
    expect(content).toContain('DEMO-CC-001');
    expect(content).toContain('Génération en cours');
    expect(content).toContain('spécimen');
  });
});
