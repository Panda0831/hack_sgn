import { ComponentFixture, TestBed } from '@angular/core/testing';
import { ActivatedRoute, provideRouter } from '@angular/router';
import { of, throwError } from 'rxjs';
import { afterEach, vi } from 'vitest';
import { RegistryApiService } from '../../../core/admin/registry-api.service';
import { AuthSessionService } from '../../../core/auth/auth-session.service';
import {
  AuthorityReport,
  DriverProfile,
  OwnerProfile,
  QRCode,
  RegistryDocument,
  Vehicle,
} from '../../../core/admin/registry-api.models';
import { RegistryPage } from './registry-page';

const badgePdfSpies = vi.hoisted(() => ({
  addImage: vi.fn(),
  save: vi.fn(),
}));

vi.mock('jspdf', () => ({
  jsPDF: class {
    setFillColor = vi.fn();
    roundedRect = vi.fn();
    setDrawColor = vi.fn();
    setTextColor = vi.fn();
    setFont = vi.fn();
    setFontSize = vi.fn();
    text = vi.fn();
    splitTextToSize = (text: string) => [text];
    addImage = badgePdfSpies.addImage;
    save = badgePdfSpies.save;
  },
}));

describe('RegistryPage', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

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
  const createdDriver: DriverProfile = {
    id: 'driver-new',
    user_id: 'user-driver-new',
    status: 'PENDING',
    first_name: 'Nadia',
    last_name: 'Rabe',
    phone: '+261340000000',
    cin: 'CIN-DRIVER',
    address: 'Toamasina',
    photo_available: true,
    is_compliant: false,
    compliance_reasons: [],
  };
  const createdOwner: OwnerProfile = {
    ...owners[0],
    id: 'owner-new',
    user_id: 'user-owner-new',
    first_name: 'Mialy',
    last_name: 'Razanaka',
    cin: 'CIN-OWNER-NEW',
  };
  const pendingDriverDocument: RegistryDocument = {
    id: 'driver-document-1',
    vehicle_id: null,
    driver_id: createdDriver.id,
    owner_id: null,
    type: 'IDENTITY_CARD',
    expires_on: '2030-01-01',
    status: 'PENDING',
  };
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
  const activeOperatingAuthorization: RegistryDocument = {
    id: 'operating-authorization-1',
    vehicle_id: activeVehicle.id,
    driver_id: null,
    owner_id: null,
    type: 'OPERATING_AUTHORIZATION',
    expires_on: '2032-08-15',
    status: 'ACTIVE',
  };
  const activeVehicleQr: QRCode = {
    id: 'qr-id',
    subject_id: activeVehicle.id,
    subject_type: 'VEHICLE',
    token: 'v1.payload.signature',
    issued_at: '2026-12-04T10:00:00Z',
  };
  const activeDriver: DriverProfile = { ...createdDriver, status: 'ACTIVE' };
  const activeDriverQr: QRCode = {
    id: 'driver-qr-id',
    subject_id: activeDriver.id,
    subject_type: 'DRIVER',
    token: 'v1.driver-payload.signature',
    issued_at: '2026-12-04T10:00:00Z',
  };
  const activeCapacityCertificate: RegistryDocument = {
    ...pendingDriverDocument,
    id: 'capacity-certificate-1',
    type: 'CAPACITY_CERTIFICATE',
    status: 'ACTIVE',
    expires_on: '2030-01-01',
  };
  const report: AuthorityReport = {
    id: 'report-1',
    reporter_id: 'police-1',
    target_type: 'VEHICLE',
    target_id: activeVehicle.id,
    inspection_id: null,
    context_vehicle_id: activeVehicle.id,
    context_driver_id: null,
    observed_at: '2026-12-04T10:00:00Z',
    reason_code: 'FALSIFICATION',
    description: 'Le document présenté semble altéré.',
    location: { type: 'Point', coordinates: [47.5, -18.9] },
    fraud_analysis_status: 'READY',
    fraud_severity: 'MEDIUM',
    fraud_analysis: {
      answer: 'Une pièce administrative est à vérifier.',
      findings: [
        {
          code: 'DOCUMENT_COMPLIANCE',
          severity: 'MEDIUM',
          title: 'Pièces à vérifier',
          detail: 'Vérifier les documents du véhicule.',
        },
      ],
      limitations: ['Aucune décision automatique n’a été prise.'],
    },
    contact_details: {
      driver: { name: 'Chauffeur Test', phone: '+261341111111' },
      owner: { name: 'Propriétaire Test', phone: '+261340000000' },
    },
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
    drivers: vi.fn(() => of([] as DriverProfile[])),
    vehicles: vi.fn(() => of([] as Vehicle[])),
    documents: vi.fn(() => of([] as RegistryDocument[])),
    assignments: vi.fn(() => of([])),
    authorityReports: vi.fn(() => of([] as AuthorityReport[])),
    takeAuthorityReport: vi.fn(() => of(report)),
    decideAuthorityReport: vi.fn(() => of({ ...report, status: 'CONFIRMED' as const })),
    validateOwner: vi.fn(() => of(owners[0])),
    validateDriver: vi.fn(() => of(null as DriverProfile | null)),
    validateVehicle: vi.fn(() => of(null)),
    validateDocument: vi.fn(() => of(null as RegistryDocument | null)),
    vehicleQr: vi.fn(() => of(activeVehicleQr)),
    driverQr: vi.fn(() => of(null as QRCode | null)),
    vehicleQrImage: vi.fn(() => of(new Blob(['<svg />'], { type: 'image/svg+xml' }))),
    driverQrImage: vi.fn(() => of(new Blob(['<svg />'], { type: 'image/svg+xml' }))),
    publicDriverQrPhoto: vi.fn(() => of(new Blob(['photo'], { type: 'image/jpeg' }))),
    revokeQr: vi.fn(() => of(null)),
    owner: vi.fn(() => of(owners[0])),
    driver: vi.fn(() => of(createdDriver)),
    vehicle: vi.fn(() => of(activeVehicle)),
    document: vi.fn(() => of(null)),
    assignment: vi.fn(() => of(null)),
    createAssignment: vi.fn(() => of(null)),
    updateAssignment: vi.fn(() => of(null)),
    createOwner: vi.fn(() => of(owners[0])),
    createDriver: vi.fn(() => of(createdDriver)),
    createDocument: vi.fn(() => of(null)),
    createVehicle: vi.fn(() => of(activeVehicle)),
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

  it('creates a new owner inline before the vehicle and retries without duplicating the owner', async () => {
    api.createOwner.mockClear();
    api.createVehicle.mockClear();
    api.createDocument.mockClear();
    api.createOwner.mockReturnValueOnce(of(createdOwner));
    api.createVehicle.mockReturnValueOnce(throwError(() => new Error('vehicle failed')));
    await createPage('ADMIN');
    const element = fixture.nativeElement as HTMLElement;

    Array.from(element.querySelectorAll('button'))
      .find((button) => button.textContent?.includes('Véhicules'))
      ?.click();
    fixture.detectChanges();
    Array.from(element.querySelectorAll('button'))
      .find((button) => button.textContent?.trim() === 'Nouveau véhicule')
      ?.click();
    fixture.detectChanges();
    const dialog = element.querySelector('.dialog') as HTMLElement;
    const form = dialog.querySelector('form') as HTMLFormElement;
    const selects = form.querySelectorAll('select');
    (selects[1] as HTMLSelectElement).value = 'new';
    selects[1].dispatchEvent(new Event('change', { bubbles: true }));
    fixture.detectChanges();

    const setInput = (labelText: string, value: string): void => {
      const label = Array.from(form.querySelectorAll('label')).find((item) =>
        item.textContent?.includes(labelText),
      );
      const input = label?.querySelector('input') as HTMLInputElement;
      input.value = value;
      input.dispatchEvent(new Event('input', { bubbles: true }));
    };
    setInput('Immatriculation', 'TM-NEW-OWNER');
    setInput('Prénom du propriétaire', 'Mialy');
    setInput('Nom du propriétaire', 'Razanaka');
    setInput('CIN du propriétaire', 'CIN-OWNER-NEW');
    setInput('Adresse du propriétaire', 'Toamasina');
    setInput('Téléphone du propriétaire', '+261340000001');
    const ownerPhotoInput = form.querySelector(
      'label input[type="file"]',
    ) as HTMLInputElement;
    Object.defineProperty(ownerPhotoInput, 'files', {
      value: [new File(['owner-photo'], 'owner.jpg', { type: 'image/jpeg' })],
    });
    ownerPhotoInput.dispatchEvent(new Event('change', { bubbles: true }));
    const documentRow = form.querySelector('.document-draft-entry') as HTMLElement;
    const expiryInput = documentRow.querySelector('input[type="date"]') as HTMLInputElement;
    expiryInput.value = '2030-01-01';
    expiryInput.dispatchEvent(new Event('input', { bubbles: true }));
    const documentFileInput = documentRow.querySelector('input[type="file"]') as HTMLInputElement;
    const documentFile = new File(['registration'], 'registration.pdf', {
      type: 'application/pdf',
    });
    Object.defineProperty(documentFileInput, 'files', { value: [documentFile] });
    documentFileInput.dispatchEvent(new Event('change', { bubbles: true }));
    form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
    fixture.detectChanges();

    expect(api.createOwner).toHaveBeenCalledOnce();
    expect(api.createVehicle).toHaveBeenCalledWith(
      expect.objectContaining({ owner_id: createdOwner.id }),
    );
    expect(element.textContent).toContain('Le propriétaire est créé.');

    form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
    fixture.detectChanges();
    expect(api.createOwner).toHaveBeenCalledOnce();
    expect(api.createVehicle).toHaveBeenCalledTimes(2);
    expect(api.createVehicle).toHaveBeenLastCalledWith(
      expect.objectContaining({ owner_id: createdOwner.id }),
    );
    expect(api.createDocument).toHaveBeenCalledWith(
      expect.objectContaining({
        vehicle_id: activeVehicle.id,
        type: 'REGISTRATION_CARD',
        file: documentFile,
      }),
    );
    expect(element.querySelector('.dialog')).toBeNull();
  });

  it('assigns a vehicle to an existing owner without creating another owner', async () => {
    api.createOwner.mockClear();
    api.createVehicle.mockClear();
    api.createDocument.mockClear();
    api.createVehicle.mockReturnValueOnce(of(activeVehicle));
    api.createDocument.mockReturnValueOnce(throwError(() => new Error('document failed')));
    await createPage('ADMIN');
    const element = fixture.nativeElement as HTMLElement;

    Array.from(element.querySelectorAll('button'))
      .find((button) => button.textContent?.includes('Véhicules'))
      ?.click();
    fixture.detectChanges();
    Array.from(element.querySelectorAll('button'))
      .find((button) => button.textContent?.trim() === 'Nouveau véhicule')
      ?.click();
    fixture.detectChanges();
    const dialog = element.querySelector('.dialog') as HTMLElement;
    const form = dialog.querySelector('form') as HTMLFormElement;
    const inputs = form.querySelectorAll('input');
    (inputs[0] as HTMLInputElement).value = 'TM-EXISTING-OWNER';
    inputs[0].dispatchEvent(new Event('input', { bubbles: true }));
    const ownerSelect = form.querySelectorAll('select')[2] as HTMLSelectElement;
    ownerSelect.value = owners[2].id;
    ownerSelect.dispatchEvent(new Event('change', { bubbles: true }));
    const documentRow = form.querySelector('.document-draft-entry') as HTMLElement;
    const expiryInput = documentRow.querySelector('input[type="date"]') as HTMLInputElement;
    expiryInput.value = '2030-02-02';
    expiryInput.dispatchEvent(new Event('input', { bubbles: true }));
    const documentFileInput = documentRow.querySelector('input[type="file"]') as HTMLInputElement;
    const documentFile = new File(['registration'], 'registration.pdf', {
      type: 'application/pdf',
    });
    Object.defineProperty(documentFileInput, 'files', { value: [documentFile] });
    documentFileInput.dispatchEvent(new Event('change', { bubbles: true }));
    form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
    fixture.detectChanges();

    expect(api.createOwner).not.toHaveBeenCalled();
    expect(api.createVehicle).toHaveBeenCalledWith(
      expect.objectContaining({ owner_id: owners[2].id }),
    );
    expect(api.createDocument).toHaveBeenCalledWith(
      expect.objectContaining({ vehicle_id: activeVehicle.id, file: documentFile }),
    );
    expect(element.querySelector('.dialog')).toBeTruthy();

    form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
    fixture.detectChanges();
    expect(api.createVehicle).toHaveBeenCalledOnce();
    expect(api.createDocument).toHaveBeenCalledTimes(2);
    expect(element.querySelector('.dialog')).toBeNull();
  });

  it('approves pending driver documents before approving the driver', async () => {
    api.drivers.mockReturnValueOnce(of([createdDriver]));
    api.documents.mockReturnValueOnce(of([pendingDriverDocument]));
    api.driver.mockReturnValueOnce(of(createdDriver));
    api.validateDocument.mockReturnValueOnce(
      of<RegistryDocument | null>({ ...pendingDriverDocument, status: 'ACTIVE' }),
    );
    api.validateDriver.mockReturnValueOnce(
      of<DriverProfile | null>({ ...createdDriver, status: 'ACTIVE' }),
    );
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(true);
    await createPage('ADMIN');
    const element = fixture.nativeElement as HTMLElement;

    expect(
      Array.from(element.querySelectorAll('nav[aria-label="Sections du registre"] button')).some(
        (button) => button.textContent?.trim().startsWith('Documents'),
      ),
    ).toBe(false);
    Array.from(element.querySelectorAll('button'))
      .find((button) => button.textContent?.includes('Chauffeurs'))
      ?.click();
    fixture.detectChanges();
    Array.from(element.querySelectorAll('button'))
      .find((button) => button.textContent?.trim() === 'Détails')
      ?.click();
    fixture.detectChanges();

    const detailDialog = element.querySelector('.dialog') as HTMLElement;
    expect(detailDialog.textContent).toContain('Documents du dossier');
    expect(detailDialog.textContent).toContain('Pièce d’identité');
    expect(detailDialog.textContent).toContain(
      'Les documents en attente seront validés automatiquement',
    );
    expect(detailDialog.textContent).toContain('Approuver le chauffeur et ses documents');
    expect(detailDialog.textContent).not.toContain('Valider');

    Array.from(detailDialog.querySelectorAll('button'))
      .find((button) => button.textContent?.includes('Approuver le chauffeur et ses documents'))
      ?.click();
    fixture.detectChanges();
    expect(api.validateDocument).toHaveBeenCalledWith(
      pendingDriverDocument.id,
      'APPROVE',
    );
    expect(api.validateDriver).toHaveBeenCalledWith(createdDriver.id, 'APPROVE', '');
    expect(api.validateDocument.mock.invocationCallOrder[0]).toBeLessThan(
      api.validateDriver.mock.invocationCallOrder[0],
    );
    expect(confirm).toHaveBeenCalled();
    expect(element.textContent).toContain('Le chauffeur et ses documents ont été approuvés.');
  });

  it('keeps the registry available and blocks driver approval when documents cannot load', async () => {
    api.drivers.mockReturnValueOnce(of([createdDriver]));
    api.documents.mockReturnValueOnce(throwError(() => new Error('Dépendance indisponible')));
    const validateDriver = api.validateDriver;
    validateDriver.mockClear();
    await createPage('ADMIN');
    const element = fixture.nativeElement as HTMLElement;

    expect(element.textContent).toContain('Owner1 Test');
    expect(element.textContent).toContain('Le registre reste accessible');
    expect(element.textContent).not.toContain('Dépendance indisponible');
    Array.from(element.querySelectorAll('button'))
      .find((button) => button.textContent?.includes('Chauffeurs'))
      ?.click();
    fixture.detectChanges();
    Array.from(element.querySelectorAll('button'))
      .find((button) => button.textContent?.trim() === 'Approuver')
      ?.click();
    fixture.detectChanges();

    expect(validateDriver).not.toHaveBeenCalled();
    expect(element.textContent).toContain(
      'Impossible d’approuver le chauffeur : les documents du dossier sont indisponibles.',
    );
  });

  it('downloads the approved driver badge PDF using the official mobile-compatible QR', async () => {
    api.drivers.mockReturnValueOnce(of([activeDriver]));
    api.documents.mockReturnValueOnce(of([activeCapacityCertificate]));
    api.driver.mockReturnValueOnce(of(activeDriver));
    api.driverQr.mockReturnValueOnce(of(activeDriverQr));
    api.driverQrImage.mockClear();
    api.publicDriverQrPhoto.mockClear();

    const NativeURL = globalThis.URL;
    class URLWithBlobMethods extends NativeURL {}
    Object.defineProperties(URLWithBlobMethods, {
      createObjectURL: { value: vi.fn(() => 'blob:badge-image') },
      revokeObjectURL: { value: vi.fn() },
    });
    vi.stubGlobal('URL', URLWithBlobMethods);
    class InstantImage {
      naturalWidth = 100;
      naturalHeight = 100;
      onload: (() => void) | null = null;
      set src(_value: string) {
        this.onload?.();
      }
    }
    vi.stubGlobal('Image', InstantImage);
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({
      drawImage: vi.fn(),
    } as unknown as CanvasRenderingContext2D);
    vi.spyOn(HTMLCanvasElement.prototype, 'toDataURL').mockReturnValue(
      'data:image/png;base64,ZmFrZQ==',
    );
    badgePdfSpies.save.mockClear();
    badgePdfSpies.addImage.mockClear();

    await createPage('ADMIN');
    const element = fixture.nativeElement as HTMLElement;
    Array.from(element.querySelectorAll('button'))
      .find((button) => button.textContent?.includes('Chauffeurs'))
      ?.click();
    fixture.detectChanges();
    Array.from(element.querySelectorAll('button'))
      .find((button) => button.textContent?.trim() === 'Détails')
      ?.click();
    fixture.detectChanges();
    await fixture.whenStable();
    fixture.detectChanges();

    const badgeButton = Array.from(element.querySelectorAll('button')).find((button) =>
      button.textContent?.includes('Télécharger le badge PDF'),
    );
    expect(badgeButton).toBeTruthy();
    badgeButton?.click();
    await fixture.whenStable();
    fixture.detectChanges();

    expect(api.publicDriverQrPhoto).toHaveBeenCalledWith(activeDriverQr.token);
    expect(api.driverQrImage).toHaveBeenCalledWith(activeDriver.id);
    expect(badgePdfSpies.addImage).toHaveBeenCalledTimes(2);
    expect(badgePdfSpies.save).toHaveBeenCalledWith(
      `mobi501-badge-chauffeur-${activeDriver.id}.pdf`,
    );
    expect(element.textContent).not.toContain('Génération du badge impossible');
  });

  it('creates a driver with a document in the same form and retries upload without duplicating', async () => {
    api.drivers.mockReturnValueOnce(of([]));
    api.createDriver.mockClear();
    api.createDocument.mockClear();
    api.createDriver.mockReturnValueOnce(of(createdDriver));
    api.createDocument.mockReturnValueOnce(of(null));
    api.createDocument.mockReturnValueOnce(throwError(() => new Error('upload failed')));
    await createPage('ADMIN');
    const element = fixture.nativeElement as HTMLElement;

    Array.from(element.querySelectorAll('button'))
      .find((button) => button.textContent?.includes('Chauffeurs'))
      ?.click();
    fixture.detectChanges();
    Array.from(element.querySelectorAll('button'))
      .find((button) => button.textContent?.trim() === 'Nouveau chauffeur')
      ?.click();
    fixture.detectChanges();

    const driverDialog = element.querySelector('.dialog') as HTMLElement;
    const personInputs = Array.from(
      driverDialog.querySelectorAll('input:not([type="file"]):not([type="date"])'),
    ) as HTMLInputElement[];
    ['Nadia', 'Rabe', 'CIN-DRIVER', 'Toamasina', '+261340000000'].forEach((value, index) => {
      personInputs[index].value = value;
      personInputs[index].dispatchEvent(new Event('input', { bubbles: true }));
    });
    const photoInput = driverDialog.querySelectorAll('input[type="file"]')[0] as HTMLInputElement;
    Object.defineProperty(photoInput, 'files', {
      value: [new File(['photo'], 'driver.jpg', { type: 'image/jpeg' })],
    });
    photoInput.dispatchEvent(new Event('change', { bubbles: true }));
    Array.from(driverDialog.querySelectorAll('button'))
      .find((button) => button.textContent?.trim() === 'Ajouter un autre document')
      ?.click();
    fixture.detectChanges();

    const documentRows = Array.from(
      driverDialog.querySelectorAll('.document-draft-entry'),
    ) as HTMLElement[];
    expect(documentRows).toHaveLength(2);
    const firstExpiry = documentRows[0].querySelector('input[type="date"]') as HTMLInputElement;
    firstExpiry.value = '2030-01-01';
    firstExpiry.dispatchEvent(new Event('input', { bubbles: true }));
    const secondExpiry = documentRows[1].querySelector('input[type="date"]') as HTMLInputElement;
    secondExpiry.value = '2031-02-02';
    secondExpiry.dispatchEvent(new Event('input', { bubbles: true }));
    const secondType = documentRows[1].querySelector('select') as HTMLSelectElement;
    secondType.value = 'CAPACITY_CERTIFICATE';
    secondType.dispatchEvent(new Event('change', { bubbles: true }));
    const documentFiles = [
      new File(['identity'], 'identity.pdf', { type: 'application/pdf' }),
      new File(['capacity'], 'capacity.pdf', { type: 'application/pdf' }),
    ];
    [1, 2].forEach((rowIndex, index) => {
      const input = driverDialog.querySelectorAll('input[type="file"]')[rowIndex] as HTMLInputElement;
      Object.defineProperty(input, 'files', { value: [documentFiles[index]] });
      input.dispatchEvent(new Event('change', { bubbles: true }));
    });
    driverDialog.querySelector('form')?.dispatchEvent(
      new Event('submit', { bubbles: true, cancelable: true }),
    );
    fixture.detectChanges();

    expect(api.createDriver).toHaveBeenCalledOnce();
    expect(api.createDocument).toHaveBeenNthCalledWith(
      1,
      expect.objectContaining({
        driver_id: createdDriver.id,
        type: 'IDENTITY_CARD',
        expires_on: '2030-01-01',
        file: documentFiles[0],
      }),
    );
    expect(api.createDocument).toHaveBeenNthCalledWith(
      2,
      expect.objectContaining({
        driver_id: createdDriver.id,
        type: 'CAPACITY_CERTIFICATE',
        expires_on: '2031-02-02',
        file: documentFiles[1],
      }),
    );
    expect(element.textContent).toContain('Les documents déjà enregistrés sont conservés');
    expect(documentRows[0].textContent).toContain('Enregistré');
    expect(element.querySelector('.dialog')).toBeTruthy();

    driverDialog.querySelector('form')?.dispatchEvent(
      new Event('submit', { bubbles: true, cancelable: true }),
    );
    fixture.detectChanges();

    expect(api.createDriver).toHaveBeenCalledOnce();
    expect(api.createDocument).toHaveBeenCalledTimes(3);
    expect(api.createDocument).toHaveBeenNthCalledWith(
      3,
      expect.objectContaining({
        driver_id: createdDriver.id,
        type: 'CAPACITY_CERTIFICATE',
        expires_on: '2031-02-02',
        file: documentFiles[1],
      }),
    );
    expect(element.querySelector('.dialog')).toBeNull();
    expect(element.textContent).toContain('Le chauffeur et ses documents ont été enregistrés.');
  });

  it('renders a scannable QR image for an active cyclo-pousse', async () => {
    api.vehicles.mockReturnValueOnce(of([activeVehicle]));
    api.documents.mockReturnValueOnce(of([activeOperatingAuthorization]));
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
    expect((fixture.nativeElement as HTMLElement).textContent).toContain('CONFORME');
    expect((fixture.nativeElement as HTMLElement).textContent).toContain(
      'Échéance du certificat d’exploitation',
    );
    expect((fixture.nativeElement as HTMLElement).textContent).toContain('2032');
  });

  it('moves reports to their standalone view and preserves human decisions', async () => {
    api.authorityReports.mockReturnValueOnce(of([report]));
    await createPage('ADMIN', true);
    fixture.detectChanges();
    const element = fixture.nativeElement as HTMLElement;
    expect(element.textContent).toContain('Signalements administratifs');
    expect(element.textContent).toContain('Le document présenté semble altéré.');
    expect(element.textContent).toContain('MobiFraud');
    expect(element.textContent).toContain('Pièces à vérifier');
    expect(element.textContent).toContain('jamais une conclusion de fraude');
    expect(element.querySelectorAll('.contact-number')).toHaveLength(0);
    const ownerContactButton = Array.from(element.querySelectorAll('button')).find((button) =>
      button.textContent?.includes('Contacter le propriétaire'),
    );
    ownerContactButton?.click();
    fixture.detectChanges();
    expect(element.querySelector('.contact-number')?.textContent).toContain('+261340000000');
    const driverContactButton = Array.from(element.querySelectorAll('button')).find((button) =>
      button.textContent?.includes('Contacter le chauffeur'),
    );
    driverContactButton?.click();
    fixture.detectChanges();
    expect(element.querySelectorAll('.contact-number')).toHaveLength(2);
    expect(element.textContent).toContain('+261341111111');
    expect(element.querySelector('a[href^="tel:"]')).toBeNull();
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

  it('does not expose a standalone documents tab or upload action', async () => {
    await createPage('ADMIN');
    const element = fixture.nativeElement as HTMLElement;
    const tabs = Array.from(
      element.querySelectorAll('nav[aria-label="Sections du registre"] button'),
    );
    expect(tabs.some((button) => button.textContent?.trim().startsWith('Documents'))).toBe(false);
    expect(element.textContent).not.toContain('Ajouter un document');
  });
});
