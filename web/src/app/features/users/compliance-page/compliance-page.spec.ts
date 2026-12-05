import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { of } from 'rxjs';
import { vi } from 'vitest';
import { RegistryApiService } from '../../../core/admin/registry-api.service';
import { CompliancePage } from './compliance-page';

describe('CompliancePage', () => {
  let fixture: ComponentFixture<CompliancePage>;
  const api = {
    owners: vi.fn(() => of([])),
    drivers: vi.fn(() =>
      of([
        {
          id: 'driver-1',
          user_id: 'user-1',
          status: 'ACTIVE',
          first_name: 'Mina',
          last_name: 'Rabe',
          phone: '',
          cin: '',
          address: '',
          photo_available: true,
          is_compliant: false,
          compliance_reasons: ['CAPACITY_CERTIFICATE'],
        },
      ]),
    ),
    vehicles: vi.fn(() => of([])),
    documents: vi.fn(() =>
      of([
        {
          id: 'document-1',
          vehicle_id: null,
          driver_id: 'driver-1',
          owner_id: null,
          type: 'CAPACITY_CERTIFICATE',
          expires_on: '2020-01-01',
          status: 'ACTIVE',
        },
      ]),
    ),
  };

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [CompliancePage],
      providers: [provideRouter([]), { provide: RegistryApiService, useValue: api }],
    }).compileComponents();
    fixture = TestBed.createComponent(CompliancePage);
    fixture.detectChanges();
  });

  it('shows backend compliance reasons and expired uploaded documents', () => {
    const content = (fixture.nativeElement as HTMLElement).textContent ?? '';
    expect(content).toContain('Mina Rabe');
    expect(content).toContain('CAPACITY_CERTIFICATE');
    expect(content).toContain('Documents expirés');
    expect(content).toContain('2020-01-01');
    expect(content).toContain('Les compteurs et graphiques reflètent les données réellement chargées');
    expect((fixture.nativeElement as HTMLElement).querySelector('button.danger')).toBeNull();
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
