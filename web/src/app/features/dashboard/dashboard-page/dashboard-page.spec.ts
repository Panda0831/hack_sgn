import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { of, throwError } from 'rxjs';
import { vi } from 'vitest';
import { AiApiService } from '../../../core/admin/ai-api.service';
import { RegistryApiService } from '../../../core/admin/registry-api.service';
import { AuthSessionService } from '../../../core/auth/auth-session.service';
import { AnalyticsApiService } from '../../../core/analytics/analytics-api.service';
import { DashboardPage } from './dashboard-page';

describe('DashboardPage', () => {
  const period = { from: '2026-07-01', to: '2026-12-05' };
  const overview = {
    period,
    limitations: [],
    active_vehicles: 10,
    compliant: 7,
    non_compliant: 2,
    unknown: 1,
  };
  const drivers = {
    period,
    limitations: [],
    active_drivers: 9,
    assigned_drivers: 7,
    compliant: 6,
    non_compliant: 2,
    unknown: 1,
  };
  const trends = {
    fleet: [
      { month: '2026-11', tuk_tuk: 4, cyclo_pousse: 2 },
      { month: '2026-12', tuk_tuk: 6, cyclo_pousse: 3 },
    ],
    inspections: [
      { month: '2026-11', compliant: 5, non_compliant: 2, unknown: 1 },
      { month: '2026-12', compliant: 8, non_compliant: 1, unknown: 0 },
    ],
  };
  const pulse = {
    period,
    last_updated_at: '2026-12-05T00:00:00Z',
    filters: { granularity: 'day' as const, category: null, zone: null, result: null },
    summary: {
      total_controls: 4,
      tuk_tuk_controls: 2,
      cyclo_pousse_controls: 1,
      unknown_category_controls: 1,
      unique_vehicles: 2,
      top_zone: 'Centre',
      top_road_axis: null,
      peak_observed_hour: 10,
    },
    category_distribution: [
      { category: 'TUK_TUK' as const, label: 'Tuk-tuk', count: 2 },
      { category: 'CYCLO_POUSSE' as const, label: 'Cyclo-pousse', count: 1 },
      { category: 'UNKNOWN' as const, label: 'Catégorie inconnue', count: 1 },
    ],
    trend: [
      { period: '2026-12-01', tuk_tuk: 1, cyclo_pousse: 0, unknown: 0 },
      { period: '2026-12-02', tuk_tuk: 1, cyclo_pousse: 1, unknown: 1 },
    ],
    hourly_activity: Array.from({ length: 24 }, (_, hour) => ({
      hour,
      tuk_tuk: hour === 10 ? 2 : 0,
      cyclo_pousse: hour === 10 ? 1 : 0,
      unknown: hour === 10 ? 1 : 0,
    })),
    zone_concentration: [{ zone: 'Centre', total: 3, tuk_tuk: 2, cyclo_pousse: 1 }],
    road_axes: [],
    compliance_by_category: [
      {
        category: 'TUK_TUK',
        label: 'Tuk-tuk',
        compliant: 1,
        non_compliant: 1,
        unknown: 0,
        determined: 2,
        compliance_rate: 50,
      },
    ],
    non_compliance_reasons: [],
    weekday_hour_heatmap: {
      period,
      observed_days: 1,
      data_available: true,
      cells: [],
    },
    fleet_coverage: [],
    controls_vs_unique_vehicles: [],
    non_compliance_by_zone: [],
    compliance_trend: [],
    limitations: ['Les zones proviennent des libellés déclarés.'],
  };

  let fixture: ComponentFixture<DashboardPage>;
  let analyticsApi: {
    getOverview: ReturnType<typeof vi.fn>;
    getDrivers: ReturnType<typeof vi.fn>;
    getDashboardTrends: ReturnType<typeof vi.fn>;
    getMobilityPulse: ReturnType<typeof vi.fn>;
    getDrivers: ReturnType<typeof vi.fn>;
    getAnomalies: ReturnType<typeof vi.fn>;
    getTraffic: ReturnType<typeof vi.fn>;
  };
  let aiApi: { chat: ReturnType<typeof vi.fn> };

  beforeEach(async () => {
    analyticsApi = {
      getOverview: vi.fn().mockReturnValue(of(overview)),
      getDrivers: vi.fn().mockReturnValue(
        of({
          period,
          limitations: [],
          active_drivers: 2,
          assigned_drivers: 1,
          compliant: 1,
          non_compliant: 1,
          unknown: 0,
        }),
      ),
      getDashboardTrends: vi.fn().mockReturnValue(of(trends)),
      getMobilityPulse: vi.fn().mockReturnValue(of(pulse)),
      getDrivers: vi.fn().mockReturnValue(of(drivers)),
      getTraffic: vi.fn().mockReturnValue(
        of({
          period,
          limitations: ['Aucune extrapolation n’est calculée.'],
          observations: 2,
          legacy_observations: 2,
          tuk_count: 5,
          cyclo_count: 4,
          observed_minutes: 15,
          traffic_levels: { FLUID: 0, NORMAL: 0, DENSE: 0, BLOCKED: 0 },
        }),
      ),
      getAnomalies: vi
        .fn()
        .mockReturnValue(of({ count: 0, next: null, previous: null, results: [] })),
    };
    aiApi = {
      chat: vi.fn().mockReturnValue(of({ answer: 'Synthèse générée par MobiAssistant.' })),
    };

    const registryApi = {
      owners: vi.fn().mockReturnValue(
        of([
          {
            id: 'owner-1',
            user_id: 'user-1',
            status: 'ACTIVE',
            first_name: 'Paul',
            last_name: 'Rakoto',
            phone: '0340000000',
            cin: 'CIN-1',
            address: 'Toamasina',
            photo_available: false,
          },
        ]),
      ),
      drivers: vi.fn().mockReturnValue(
        of([
          {
            id: 'driver-1',
            user_id: 'user-2',
            status: 'ACTIVE',
            first_name: 'Jean',
            last_name: 'Rabe',
            phone: '0330000000',
            cin: 'CIN-2',
            address: 'Toamasina',
            photo_available: false,
            is_compliant: false,
            compliance_reasons: ['CAPACITY_CERTIFICATE'],
          },
        ]),
      ),
      vehicles: vi.fn().mockReturnValue(
        of([
          {
            id: 'vehicle-1',
            registration_number: 'TK-001',
            type: 'TUK_TUK',
            owner_id: 'owner-1',
            status: 'ACTIVE',
            is_compliant: true,
            declared_zone: 'Centre',
            photo_available: false,
            compliance_reasons: [],
          },
          {
            id: 'vehicle-2',
            registration_number: 'CP-001',
            type: 'CYCLO_POUSSE',
            owner_id: 'owner-1',
            status: 'ACTIVE',
            is_compliant: false,
            declared_zone: 'Centre',
            photo_available: false,
            compliance_reasons: ['OPERATING_AUTHORIZATION'],
          },
        ]),
      ),
      documents: vi.fn().mockReturnValue(
        of([
          {
            id: 'document-1',
            vehicle_id: 'vehicle-2',
            driver_id: null,
            owner_id: null,
            type: 'OPERATING_AUTHORIZATION',
            expires_on: '2026-01-01',
            status: 'ACTIVE',
          },
        ]),
      ),
      authorityReports: vi.fn().mockReturnValue(
        of([
          { id: 'report-1', status: 'SUBMITTED' },
          { id: 'report-2', status: 'CONFIRMED' },
        ]),
      ),
      inspections: vi.fn().mockReturnValue(
        of({ count: 12, next: null, previous: null, results: [] }),
      ),
      issuedDocuments: vi.fn().mockReturnValue(of([{ status: 'ISSUED' }])),
    };

    await TestBed.configureTestingModule({
      imports: [DashboardPage],
      providers: [
        provideRouter([]),
        { provide: AnalyticsApiService, useValue: analyticsApi },
        { provide: RegistryApiService, useValue: registryApi },
        {
          provide: AuthSessionService,
          useValue: { account: { role: 'MUNICIPAL_AGENT' } },
        },
        { provide: AiApiService, useValue: aiApi },
      ],
    }).compileComponents();

    fixture = TestBed.createComponent(DashboardPage);
    fixture.detectChanges();
  });

  it('renders registry KPIs and dynamic monthly charts from API data', () => {
    const element = fixture.nativeElement as HTMLElement;
    const selectedPeriod = expect.objectContaining({
      from: expect.any(String),
      to: expect.any(String),
    });

    expect(analyticsApi.getOverview).toHaveBeenCalledWith(selectedPeriod, '');
    expect(analyticsApi.getDashboardTrends).toHaveBeenCalledWith(selectedPeriod, '');
    expect(analyticsApi.getMobilityPulse).toHaveBeenCalledWith(selectedPeriod, {
      zone: undefined,
      granularity: 'day',
    });
    expect(analyticsApi.getDrivers).toHaveBeenCalledWith(selectedPeriod);
    expect(element.textContent).toContain('Commune urbaine de Toamasina');
    expect(element.textContent).toContain('Tuk-tuk');
    expect(element.textContent).toContain('4 contrôles');
    expect(element.textContent).toContain('6 · Conformité par catégorie');
    expect(element.textContent).toContain('Cyclo-pousse');
    expect(element.textContent).toContain('Signalements ouverts');
    expect(element.textContent).toContain('Contrôles enregistrés');
    expect(element.textContent).toContain('12');
    expect(element.textContent).toContain('Titres délivrés');
    expect(element.querySelectorAll('.chart-line')).toHaveLength(2);
    expect(element.querySelectorAll('.inspection-bar')).toHaveLength(6);
    expect(element.textContent).toContain('Autorisation d’exploitation');
    expect(element.textContent).toContain('Synthèse intelligente — MobiAssistant');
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
    const activePeriod = analyticsApi.getOverview.mock.calls[0][0] as {
      from: string;
      to: string;
    };
    const previousPeriod = analyticsApi.getOverview.mock.calls[1][0] as {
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
    analyticsApi.getOverview.mockReset();
    analyticsApi.getOverview.mockImplementation((requestPeriod: { from: string; to: string }) =>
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
    analyticsApi.getTraffic.mockReset();
    analyticsApi.getTraffic.mockImplementation((requestPeriod: { from: string; to: string }) =>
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
    const comparisonContent = fixture.nativeElement.textContent as string;
    expect(comparisonContent).toContain('Véhicules créés, conformité à date et observations enregistrées.');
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

  it('requests a MobiAssistant summary only after explicit user action', () => {
    const button = (fixture.nativeElement as HTMLElement).querySelector(
      '.dashboard-assistant button',
    ) as HTMLButtonElement;
    button.click();
    fixture.detectChanges();

    expect(aiApi.chat).toHaveBeenCalledOnce();
    expect(fixture.nativeElement.textContent).toContain('Synthèse générée par MobiAssistant.');
  });

  it('keeps the dashboard usable when the anomalies endpoint fails', () => {
    fixture.destroy();
    analyticsApi.getAnomalies.mockReturnValue(
      throwError(() => new Error('anomalies unavailable')),
    );
    fixture = TestBed.createComponent(DashboardPage);
    fixture.detectChanges();

    const content = fixture.nativeElement.textContent as string;
    expect(content).toContain('Impossible de charger les anomalies à vérifier.');
    expect(content).toContain('Véhicules actifs');
    expect(content).toContain('Conducteurs actifs');
    expect(content).toContain('tuk-tuk');
  });

  it('keeps the dashboard usable when driver statistics fail', () => {
    fixture.destroy();
    analyticsApi.getDrivers.mockReturnValue(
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
    expect(analyticsApi.getOverview).toHaveBeenCalledTimes(2);
    expect(analyticsApi.getDrivers).toHaveBeenCalledTimes(1);
    expect(analyticsApi.getAnomalies).toHaveBeenCalledTimes(1);
    expect(analyticsApi.getTraffic).toHaveBeenCalledTimes(2);
  });
});
