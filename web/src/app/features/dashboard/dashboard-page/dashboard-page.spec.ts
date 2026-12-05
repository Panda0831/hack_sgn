import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { of, throwError } from 'rxjs';
import { vi } from 'vitest';
import { RegistryApiService } from '../../../core/admin/registry-api.service';
import { AuthSessionService } from '../../../core/auth/auth-session.service';
import { AnalyticsApiService } from '../../../core/analytics/analytics-api.service';
import { DashboardPage } from './dashboard-page';

describe('DashboardPage', () => {
  const period = { from: '2026-12-01', to: '2026-12-04' };
  const overview = {
    period,
    limitations: ['Statuts calculés à la date de la requête.'],
    active_vehicles: 12,
    compliant: 8,
    non_compliant: 2,
    unknown: 2,
  };
  const drivers = {
    period,
    limitations: ['La conformité est calculée à la date de consultation.'],
    active_drivers: 9,
    assigned_drivers: 7,
    compliant: 6,
    non_compliant: 2,
    unknown: 1,
  };
  let api: {
    getOverview: ReturnType<typeof vi.fn>;
    getDrivers: ReturnType<typeof vi.fn>;
    getAnomalies: ReturnType<typeof vi.fn>;
    getTraffic: ReturnType<typeof vi.fn>;
  };
  const registryApi = {
    owners: vi.fn().mockReturnValue(of([])),
    drivers: vi.fn().mockReturnValue(of([])),
    vehicles: vi.fn().mockReturnValue(of([])),
    documents: vi.fn().mockReturnValue(of([])),
    inspections: vi.fn().mockReturnValue(of({ count: 0, next: null, previous: null, results: [] })),
  };
  let fixture: ComponentFixture<DashboardPage>;

  beforeEach(async () => {
    api = {
      getOverview: vi.fn().mockReturnValue(of(overview)),
      getDrivers: vi.fn().mockReturnValue(of(drivers)),
      getAnomalies: vi.fn().mockReturnValue(of({
        count: 0,
        next: null,
        previous: null,
        results: [],
      })),
      getTraffic: vi.fn().mockReturnValue(of({
        period,
        limitations: ['Aucune extrapolation n’est calculée.'],
        observations: 2,
        legacy_observations: 2,
        tuk_count: 5,
        cyclo_count: 4,
        observed_minutes: 15,
      })),
    };

    await TestBed.configureTestingModule({
      imports: [DashboardPage],
      providers: [
        provideRouter([]),
        { provide: AnalyticsApiService, useValue: api },
        { provide: RegistryApiService, useValue: registryApi },
        { provide: AuthSessionService, useValue: { account: { role: 'ADMIN' } } },
      ],
    }).compileComponents();

    fixture = TestBed.createComponent(DashboardPage);
    fixture.detectChanges();
  });

  it('loads the four endpoints for the selected period and renders the analytics', () => {
    const selectedPeriod = expect.objectContaining({
      from: expect.any(String),
      to: expect.any(String),
    });
    expect(api.getOverview).toHaveBeenCalledWith(selectedPeriod, '');
    expect(api.getDrivers).toHaveBeenCalledWith(selectedPeriod);
    expect(api.getAnomalies).toHaveBeenCalledWith(selectedPeriod);
    expect(api.getTraffic).toHaveBeenCalledWith(selectedPeriod, '');

    const content = fixture.nativeElement.textContent as string;
    expect(content).toContain('Véhicules actifs');
    expect(content).toContain('Conducteurs actifs');
    expect(content).toContain('Affectés');
    expect(content).toContain('9');
    expect(content).toContain('Véhicules actifs créés pendant la période sélectionnée');
    expect(content).toContain('Conformes');
    expect(content).toContain('Conformité inconnue');
    expect(fixture.nativeElement.querySelector('.dashboard-intro-card')).toBeTruthy();
    expect(
      fixture.nativeElement.querySelector('.dashboard-intro-illustration svg')
        ?.getAttribute('aria-hidden'),
    ).toBe('true');
    expect(content).toContain('Aucun signalement détecté');
    expect(content).toContain('tuk-tuk');
    expect(content).toContain('cyclo-pousse');
    expect(content).toContain('sur 15 minutes');
  });

  it('compares fleet, compliance and traffic with the immediately preceding period', () => {
    const activePeriod = api.getOverview.mock.calls[0][0] as {
      from: string;
      to: string;
    };
    const previousPeriod = api.getOverview.mock.calls[1][0] as {
      from: string;
      to: string;
    };
    const dayBefore = new Date(`${activePeriod.from}T00:00:00Z`);
    dayBefore.setUTCDate(dayBefore.getUTCDate() - 1);
    expect(previousPeriod.to).toBe(dayBefore.toISOString().slice(0, 10));
    const activeDays =
      (new Date(`${activePeriod.to}T00:00:00Z`).getTime() -
        new Date(`${activePeriod.from}T00:00:00Z`).getTime()) /
        86_400_000 +
      1;
    const previousDays =
      (new Date(`${previousPeriod.to}T00:00:00Z`).getTime() -
        new Date(`${previousPeriod.from}T00:00:00Z`).getTime()) /
        86_400_000 +
      1;
    expect(previousDays).toBe(activeDays);

    fixture.destroy();
    api.getOverview.mockReset();
    api.getOverview.mockImplementation((requestPeriod: { from: string; to: string }) =>
      of(
        requestPeriod.from === activePeriod.from
          ? {
              ...overview,
              period: requestPeriod,
              active_vehicles: 30,
              compliant: 20,
            }
          : {
              ...overview,
              period: requestPeriod,
              active_vehicles: 3,
              compliant: 1,
            },
      ),
    );
    api.getTraffic.mockReset();
    api.getTraffic.mockImplementation((requestPeriod: { from: string; to: string }) =>
      of({
        period: requestPeriod,
        limitations: [],
        observations: requestPeriod.from === activePeriod.from ? 30 : 10,
        tuk_count: 0,
        cyclo_count: 0,
        observed_minutes: 0,
      }),
    );
    fixture = TestBed.createComponent(DashboardPage);
    fixture.detectChanges();

    const cards = fixture.nativeElement.querySelectorAll('.trend-card');
    expect(cards).toHaveLength(3);
    const content = fixture.nativeElement.textContent as string;
    expect(content).toContain('Véhicules créés, conformité à date et observations enregistrées.');
    expect(cards[0].textContent).toContain('+27 · 900%');
    expect(cards[1].textContent).toContain('+33 points');
    expect(cards[2].textContent).toContain('+20 · 200%');
    expect(fixture.nativeElement.querySelectorAll('.trend-chart')).toHaveLength(3);
    expect(fixture.nativeElement.querySelectorAll('.trend-chart__row')).toHaveLength(6);
    expect(cards[1].textContent).toContain('33%');
    expect(cards[1].textContent).toContain('67%');
    expect(cards[0].querySelector('.trend-chart__bar--previous')?.getAttribute('style'))
      .toContain('0.1');
  });

  it('keeps other sections visible when the anomalies endpoint fails', () => {
    fixture.destroy();
    api.getAnomalies.mockReturnValue(
      throwError(() => new Error('anomalies unavailable')),
    );
    fixture = TestBed.createComponent(DashboardPage);
    fixture.detectChanges();

    const content = fixture.nativeElement.textContent as string;
    expect(content).toContain('Impossible de charger les anomalies.');
    expect(content).toContain('Véhicules actifs');
    expect(content).toContain('Conducteurs actifs');
    expect(content).toContain('tuk-tuk');
  });

  it('keeps the dashboard usable when driver statistics fail', () => {
    fixture.destroy();
    api.getDrivers.mockReturnValue(
      throwError(() => new Error('drivers unavailable')),
    );
    fixture = TestBed.createComponent(DashboardPage);
    fixture.detectChanges();

    const content = fixture.nativeElement.textContent as string;
    expect(content).toContain('Impossible de charger les statistiques conducteurs.');
    expect(content).toContain('Véhicules actifs');
    expect(content).toContain('tuk-tuk');
  });

  it('rejects a reversed date range without reloading the endpoints', () => {
    const toInput = fixture.nativeElement.querySelector(
      'input[formControlName="to"]',
    ) as HTMLInputElement;
    const nextDay = new Date(`${toInput.value}T00:00:00Z`);
    nextDay.setUTCDate(nextDay.getUTCDate() + 1);
    const fromInput = fixture.nativeElement.querySelector(
      'input[formControlName="from"]',
    ) as HTMLInputElement;
    fromInput.value = nextDay.toISOString().slice(0, 10);
    fromInput.dispatchEvent(new Event('input'));
    fixture.detectChanges();

    const form = fixture.nativeElement.querySelector('form') as HTMLFormElement;
    form.dispatchEvent(new Event('submit'));
    fixture.detectChanges();

    expect(fixture.nativeElement.textContent).toContain(
      'La date de fin doit être postérieure ou égale à la date de début.',
    );
    expect(api.getOverview).toHaveBeenCalledTimes(2);
    expect(api.getDrivers).toHaveBeenCalledTimes(1);
    expect(api.getAnomalies).toHaveBeenCalledTimes(1);
    expect(api.getTraffic).toHaveBeenCalledTimes(2);
  });
});
