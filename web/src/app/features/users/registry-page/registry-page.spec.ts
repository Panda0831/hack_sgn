import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { of } from 'rxjs';
import { vi } from 'vitest';
import { RegistryApiService } from '../../../core/admin/registry-api.service';
import { AuthSessionService } from '../../../core/auth/auth-session.service';
import { OwnerProfile } from '../../../core/admin/registry-api.models';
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
  const api = {
    owners: vi.fn(() => of(owners)),
    drivers: vi.fn(() => of([])),
    vehicles: vi.fn(() => of([])),
    documents: vi.fn(() => of([])),
    assignments: vi.fn(() => of([])),
    validateOwner: vi.fn(() => of(owners[0])),
    validateDriver: vi.fn(() => of(null)),
    validateVehicle: vi.fn(() => of(null)),
    validateDocument: vi.fn(() => of(null)),
    issueVehicleQr: vi.fn(() => of(null)),
    issueDriverQr: vi.fn(() => of(null)),
    vehicleQr: vi.fn(() => of(null)),
    driverQr: vi.fn(() => of(null)),
    revokeQr: vi.fn(() => of(null)),
    owner: vi.fn(() => of(owners[0])),
    driver: vi.fn(() => of(null)),
    vehicle: vi.fn(() => of(null)),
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
});
