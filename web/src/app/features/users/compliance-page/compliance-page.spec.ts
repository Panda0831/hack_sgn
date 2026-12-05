import { ComponentFixture, TestBed } from '@angular/core/testing';
import { HttpErrorResponse } from '@angular/common/http';
import { provideRouter } from '@angular/router';
import { of, throwError } from 'rxjs';
import { vi } from 'vitest';
import { AuthSessionService } from '../../../core/auth/auth-session.service';
import { RegistryApiService } from '../../../core/admin/registry-api.service';
import { CompliancePage } from './compliance-page';

function dateFromToday(days: number): string {
  const date = new Date();
  date.setDate(date.getDate() + days);
  const month = String(date.getMonth() + 1).padStart(2, '0');
  const day = String(date.getDate()).padStart(2, '0');
  return `${date.getFullYear()}-${month}-${day}`;
}

describe('CompliancePage', () => {
  let fixture: ComponentFixture<CompliancePage>;
  const api = {
    drivers: vi.fn(() =>
      of([
        {
          id: 'driver-1',
          user_id: 'user-1',
          status: 'ACTIVE',
          first_name: 'Mina',
          last_name: 'Rabe',
          phone: '+261340000001',
          cin: '',
          address: '',
          photo_available: true,
          is_compliant: false,
          compliance_reasons: ['PURPLE_CARD'],
        },
      ]),
    ),
    owners: vi.fn(() =>
      of([
        {
          id: 'owner-1',
          user_id: 'user-2',
          status: 'ACTIVE',
          first_name: 'Tiana',
          last_name: 'Rakoto',
          phone: '+261340000002',
          cin: '',
          address: '',
          photo_available: true,
        },
      ]),
    ),
    vehicles: vi.fn(() =>
      of([
        {
          id: 'vehicle-1',
          registration_number: 'TUK-501',
          type: 'TUK_TUK',
          owner_id: 'owner-1',
          status: 'ACTIVE',
          is_compliant: false,
          declared_zone: '',
          photo_available: true,
          compliance_reasons: ['INSURANCE'],
        },
      ]),
    ),
    documents: vi.fn(() =>
      of([
        {
          id: 'expired-driver-document',
          vehicle_id: null,
          driver_id: 'driver-1',
          owner_id: null,
          type: 'PURPLE_CARD',
          expires_on: '2020-01-01',
          status: 'ACTIVE',
        },
        {
          id: 'near-vehicle-document',
          vehicle_id: 'vehicle-1',
          driver_id: null,
          owner_id: null,
          type: 'INSURANCE',
          expires_on: dateFromToday(10),
          status: 'ACTIVE',
        },
        {
          id: 'near-owner-document',
          vehicle_id: null,
          driver_id: null,
          owner_id: 'owner-1',
          type: 'IDENTITY_CARD',
          expires_on: dateFromToday(20),
          status: 'ACTIVE',
        },
        {
          id: 'far-document',
          vehicle_id: 'vehicle-1',
          driver_id: null,
          owner_id: null,
          type: 'VIGNETTE',
          expires_on: dateFromToday(60),
          status: 'ACTIVE',
        },
        {
          id: 'superseded-expired-document',
          vehicle_id: null,
          driver_id: 'driver-1',
          owner_id: null,
          type: 'DRIVER_LICENSE',
          expires_on: '2020-01-01',
          status: 'ACTIVE',
        },
        {
          id: 'replacement-document',
          vehicle_id: null,
          driver_id: 'driver-1',
          owner_id: null,
          type: 'DRIVER_LICENSE',
          expires_on: dateFromToday(60),
          status: 'ACTIVE',
        },
      ]),
    ),
    createDocument: vi.fn(() =>
      of({
        id: 'replacement-upload',
        vehicle_id: null,
        driver_id: 'driver-1',
        owner_id: null,
        type: 'PURPLE_CARD',
        expires_on: dateFromToday(365),
        status: 'PENDING',
      }),
    ),
    validateDocument: vi.fn((id: string) =>
      of({
        id,
        vehicle_id: null,
        driver_id: 'driver-1',
        owner_id: null,
        type: 'PURPLE_CARD',
        expires_on: dateFromToday(365),
        status: 'ACTIVE',
      }),
    ),
    driverQr: vi.fn(() =>
      of({
        id: 'qr-driver-1',
        subject_id: 'driver-1',
        subject_type: 'DRIVER',
        token: 'opaque-token',
        issued_at: new Date().toISOString(),
      }),
    ),
    issueDriverQr: vi.fn(() =>
      of({
        id: 'qr-driver-new',
        subject_id: 'driver-1',
        subject_type: 'DRIVER',
        token: 'new-opaque-token',
        issued_at: new Date().toISOString(),
      }),
    ),
    driverQrImage: vi.fn(() => of(new Blob(['qr'], { type: 'image/svg+xml' }))),
    vehicleQr: vi.fn(() =>
      of({
        id: 'qr-vehicle-1',
        subject_id: 'vehicle-1',
        subject_type: 'VEHICLE',
        token: 'opaque-token',
        issued_at: new Date().toISOString(),
      }),
    ),
    vehicleQrImage: vi.fn(() => of(new Blob(['qr'], { type: 'image/svg+xml' }))),
    revokeQr: vi.fn(() => of({ id: 'qr-driver-1', revoked_at: new Date().toISOString() })),
  };

  beforeEach(async () => {
    vi.clearAllMocks();
    await TestBed.configureTestingModule({
      imports: [CompliancePage],
      providers: [provideRouter([]), { provide: RegistryApiService, useValue: api }],
    }).compileComponents();
    TestBed.inject(AuthSessionService).setAccount({
      id: 'admin-1',
      email: 'admin@example.test',
      role: 'ADMIN',
    });
    fixture = TestBed.createComponent(CompliancePage);
    fixture.detectChanges();
  });

  afterEach(() => {
    TestBed.inject(AuthSessionService).clear();
  });

  it('classifies expiring driver, owner and vehicle documents and excludes superseded records', () => {
    const page = fixture.nativeElement as HTMLElement;
    const content = page.textContent ?? '';

    expect(content).toContain('3 échéance(s) à traiter');
    expect(content).toContain('Mina Rabe');
    expect(content).toContain('purple card');
    expect(content).toContain('Documents expirés');
    expect(content).toContain('2020-01-01');
    expect(content).toContain('Les rappels sont simulés dans cette interface');
    expect((fixture.nativeElement as HTMLElement).querySelector('button.danger')).toBeDefined();
    expect(content).toContain('Tiana Rakoto');
    expect(content).toContain('TUK-501');
    expect(content).toContain('Expire dans 10 jours');
    expect(content).not.toContain('superseded-expired-document');
    expect(content).not.toContain('VIGNETTE');
  });

  it('marks a reminder as simulated without presenting it as an actual SMS', () => {
    const button = Array.from(
      (fixture.nativeElement as HTMLElement).querySelectorAll('button'),
    ).find((item) => item.textContent?.includes('Simuler le rappel'));
    expect(button).toBeDefined();
    button!.click();
    fixture.detectChanges();

    const content = (fixture.nativeElement as HTMLElement).textContent ?? '';
    expect(content).toContain('Rappel simulé vers +261340000001');
    expect(content).toContain('Aucun SMS réel n’a été envoyé.');
    expect(content).toContain('Merci de transmettre le justificatif renouvelé');
    expect(api.createDocument).not.toHaveBeenCalled();
  });

  it('uploads and validates a replacement document, then reloads its QR image', () => {
    api.driverQr.mockReturnValueOnce(
      throwError(() => new HttpErrorResponse({ status: 404 })),
    );
    const page = fixture.nativeElement as HTMLElement;
    const row = Array.from(page.querySelectorAll('tbody tr')).find((item) =>
      item.textContent?.includes('purple card'),
    );
    const openButton = Array.from(row!.querySelectorAll('button')).find((item) =>
      item.textContent?.includes('Déposer une nouvelle pièce'),
    );
    openButton!.click();
    fixture.detectChanges();

    const fileInput = row!.querySelector('input[type="file"]') as HTMLInputElement;
    Object.defineProperty(fileInput, 'files', {
      value: [new File(['renewed document'], 'purple-card.pdf', { type: 'application/pdf' })],
    });
    fileInput.dispatchEvent(new Event('change'));
    fixture.detectChanges();

    const form = row!.querySelector('form')!;
    const submit = Array.from(form.querySelectorAll('button')).find((item) =>
      item.textContent?.includes('Déposer et valider'),
    );
    expect(submit?.disabled).toBe(false);
    form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
    fixture.detectChanges();

    expect(api.createDocument).toHaveBeenCalledWith(
      expect.objectContaining({
        driver_id: 'driver-1',
        type: 'PURPLE_CARD',
      }),
    );
    expect(api.validateDocument).toHaveBeenCalledWith('replacement-upload', 'APPROVE');
    expect(api.driverQr).toHaveBeenCalledWith('driver-1');
    expect(api.issueDriverQr).toHaveBeenCalledWith('driver-1');
    expect(api.driverQrImage).toHaveBeenCalledWith('driver-1');
  });

  it('only offers QR revocation after expiry and requires a reason and confirmation', () => {
    const page = fixture.nativeElement as HTMLElement;
    const row = Array.from(page.querySelectorAll('tbody tr')).find((item) =>
      item.textContent?.includes('purple card'),
    );
    const revokeButton = Array.from(row!.querySelectorAll('button')).find((item) =>
      item.textContent?.includes('Révoquer le QR'),
    );
    expect(revokeButton).toBeDefined();

    vi.spyOn(window, 'prompt').mockReturnValue('Absence de réponse après échéance');
    vi.spyOn(window, 'confirm').mockReturnValue(true);
    revokeButton!.click();

    expect(api.driverQr).toHaveBeenCalledWith('driver-1');
    expect(api.revokeQr).toHaveBeenCalledWith(
      'qr-driver-1',
      'Absence de réponse après échéance',
    );
  });

  it('renders a chart from the loaded compliance data and filters tracked records', () => {
    const element = fixture.nativeElement as HTMLElement;
    expect(element.querySelectorAll('.chart-row')).toHaveLength(5);
    expect(element.querySelector('.tracking-case')?.textContent).toContain('Mina Rabe');

    const search = element.querySelector<HTMLInputElement>('.tracking-search input');
    expect(search).not.toBeNull();
    search!.value = 'aucun résultat';
    search!.dispatchEvent(new Event('input', { bubbles: true }));
    fixture.detectChanges();

    expect(element.querySelector('.tracking-case')).toBeNull();
    expect(element.textContent).toContain('Aucun dossier ne correspond à cette recherche');
  });
});
