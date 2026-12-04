import { ComponentFixture, TestBed } from '@angular/core/testing';
import { ActivatedRoute, provideRouter } from '@angular/router';
import { of } from 'rxjs';
import { afterEach, vi } from 'vitest';
import { RegistryApiService } from '../../../core/admin/registry-api.service';
import { AuthSessionService } from '../../../core/auth/auth-session.service';
import {
  AuthorityReport,
  OwnerProfile,
  QRCode,
  Vehicle,
} from '../../../core/admin/registry-api.models';
import { RegistryPage } from './registry-page';

describe('RegistryPage', () => {
  afterEach(() => vi.unstubAllGlobals());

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
  const api = {
    owners: vi.fn(() => of(owners)),
    drivers: vi.fn(() => of([])),
    vehicles: vi.fn(() => of([] as Vehicle[])),
    documents: vi.fn(() => of([])),
    assignments: vi.fn(() => of([])),
    authorityReports: vi.fn(() => of([] as AuthorityReport[])),
    takeAuthorityReport: vi.fn(() => of(report)),
    decideAuthorityReport: vi.fn(() => of({ ...report, status: 'CONFIRMED' as const })),
    validateOwner: vi.fn(() => of(owners[0])),
    validateDriver: vi.fn(() => of(null)),
    validateVehicle: vi.fn(() => of(null)),
    validateDocument: vi.fn(() => of(null)),
    vehicleQr: vi.fn(() => of(activeVehicleQr)),
    driverQr: vi.fn(() => of(null)),
    vehicleQrImage: vi.fn(() => of(new Blob(['<svg />'], { type: 'image/svg+xml' }))),
    driverQrImage: vi.fn(() => of(new Blob(['<svg />'], { type: 'image/svg+xml' }))),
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

  async function createPage(role: string, reportsOnly = false): Promise<void> {
    await TestBed.configureTestingModule({
      imports: [RegistryPage],
      providers: [
        provideRouter([]),
        {
          provide: ActivatedRoute,
          useValue: { snapshot: { data: reportsOnly ? { registryMode: 'reports' } : {} } },
        },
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
    const NativeURL = globalThis.URL;
    class URLWithBlobMethods extends NativeURL {}
    Object.defineProperties(URLWithBlobMethods, {
      createObjectURL: { value: vi.fn(() => 'blob:qr-image') },
      revokeObjectURL: { value: vi.fn() },
    });
    vi.stubGlobal('URL', URLWithBlobMethods);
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
      '.qr-print-image',
    ) as HTMLImageElement;
    expect(image).toBeTruthy();
    expect(image.src).toBe('blob:qr-image');
    expect((fixture.nativeElement as HTMLElement).textContent).toContain('Le jeton reste masqué.');
  });

  it('moves reports to their standalone view and preserves human decisions', async () => {
    api.authorityReports.mockReturnValueOnce(of([report]));
    await createPage('ADMIN', true);
    fixture.detectChanges();
    const element = fixture.nativeElement as HTMLElement;
    expect(element.textContent).toContain('Signalements administratifs');
    expect(element.textContent).toContain('Le document présenté semble altéré.');
    expect(element.querySelector('.tabs')).toBeNull();

    Array.from(element.querySelectorAll('button'))
      .find((button) => button.textContent?.trim() === 'Décider')
      ?.click();
    fixture.detectChanges();
    const reason = element.querySelector('textarea') as HTMLTextAreaElement;
    reason.value = 'Contrôle des éléments effectué.';
    reason.dispatchEvent(new Event('input'));
    fixture.detectChanges();
    Array.from(element.querySelectorAll('button'))
      .find((button) => button.textContent?.trim() === 'Confirmer')
      ?.click();
    fixture.detectChanges();

    expect(api.decideAuthorityReport).toHaveBeenCalledWith(
      report.id,
      'CONFIRM',
      'Contrôle des éléments effectué.',
    );
    expect(element.textContent).toContain('Le signalement a été confirmé.');
  });

  it('does not expose certificate or authorization generation actions', async () => {
    await createPage('ADMIN');
    const content = (fixture.nativeElement as HTMLElement).textContent ?? '';
    expect(content).not.toContain('Titres officiels');
    expect(content).not.toContain('Émettre un titre');
    expect(content).not.toContain('Renouveler');
  });

  it('keeps signalements out of the registry tab navigation', async () => {
    await createPage('ADMIN');
    const tabs = (fixture.nativeElement as HTMLElement).querySelector('.tabs')?.textContent ?? '';
    expect(tabs).not.toContain('Signalements');
  });

  it('limits document upload types to the selected vehicle type', async () => {
    api.vehicles.mockReturnValueOnce(of([activeVehicle]));
    await createPage('ADMIN');
    const element = fixture.nativeElement as HTMLElement;
    Array.from(element.querySelectorAll('button'))
      .find((button) => button.textContent?.includes('Documents'))
      ?.click();
    fixture.detectChanges();
    Array.from(element.querySelectorAll('button'))
      .find((button) => button.textContent?.includes('Ajouter un document'))
      ?.click();
    fixture.detectChanges();

    const target = Array.from(element.querySelectorAll('label'))
      .find((label) => label.textContent?.includes('Cible'))
      ?.querySelector('select') as HTMLSelectElement;
    target.value = activeVehicle.id;
    target.dispatchEvent(new Event('change'));
    fixture.detectChanges();

    const types = Array.from(element.querySelectorAll('label'))
      .find((label) => label.textContent?.includes('Type de document'))
      ?.querySelector('select') as HTMLSelectElement;
    const values = Array.from(types.options).map((option) => option.value);
    expect(values).toContain('VIGNETTE');
    expect(values).not.toContain('PATENTE');
  });
});
