import { provideHttpClient, withInterceptors } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { authTokenInterceptor } from '../auth/auth-token.interceptor';
import { AuthSessionService } from '../auth/auth-session.service';
import { AnalyticsApiService } from './analytics-api.service';

describe('AnalyticsApiService', () => {
  let service: AnalyticsApiService;
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [
        provideHttpClient(withInterceptors([authTokenInterceptor])),
        provideHttpClientTesting(),
      ],
    });
    service = TestBed.inject(AnalyticsApiService);
    http = TestBed.inject(HttpTestingController);
    TestBed.inject(AuthSessionService).setTokens({
      access: 'test-access-token',
      refresh: 'test-refresh-token',
    });
  });

  afterEach(() => http.verify());

  it('requests overview with the selected period and sends the JWT', () => {
    service.getOverview({ from: '2026-12-01', to: '2026-12-04' }).subscribe();

    const request = http.expectOne('/api/v1/analytics/overview/?from=2026-12-01&to=2026-12-04');
    expect(request.request.method).toBe('GET');
    expect(request.request.headers.has('Authorization')).toBe(true);
    request.flush({
      period: { from: '2026-12-01', to: '2026-12-04' },
      limitations: [],
      active_vehicles: 12,
      compliant: 8,
      non_compliant: 2,
      unknown: 2,
    });
  });

  it('adds a non-empty zone only to the overview request', () => {
    service.getOverview({ from: '2026-12-01', to: '2026-12-04' }, '  centre  ').subscribe();

    const request = http.expectOne(
      '/api/v1/analytics/overview/?from=2026-12-01&to=2026-12-04&zone=centre',
    );
    expect(request.request.params.get('zone')).toBe('centre');
    request.flush({
      period: { from: '2026-12-01', to: '2026-12-04' },
      limitations: [],
      active_vehicles: 0,
      compliant: 0,
      non_compliant: 0,
      unknown: 0,
    });
  });

  it('omits a blank zone instead of sending an empty query parameter', () => {
    service.getOverview({ from: '2026-12-01', to: '2026-12-04' }, '   ').subscribe();

    const request = http.expectOne('/api/v1/analytics/overview/?from=2026-12-01&to=2026-12-04');
    expect(request.request.params.has('zone')).toBe(false);
    request.flush({
      period: { from: '2026-12-01', to: '2026-12-04' },
      limitations: [],
      active_vehicles: 0,
      compliant: 0,
      non_compliant: 0,
      unknown: 0,
    });
  });

  it('requests the first anomalies page without unsupported filters', () => {
    service.getAnomalies({ from: '2026-12-01', to: '2026-12-04' }).subscribe();

    const request = http.expectOne(
      '/api/v1/analytics/anomalies/?from=2026-12-01&to=2026-12-04&page=1',
    );
    expect(request.request.method).toBe('GET');
    request.flush({ count: 0, next: null, previous: null, results: [] });
  });

  it('requests inspection-backed Mobility Pulse aggregates with the shared filters', () => {
    service
      .getMobilityPulse(
        { from: '2026-12-01', to: '2026-12-04' },
        {
          granularity: 'week',
          category: 'TUK_TUK',
          result: 'NON_COMPLIANT',
          zone: 'centre',
        },
      )
      .subscribe();

    const request = http.expectOne(
      '/api/v1/analytics/mobility-pulse/?from=2026-12-01&to=2026-12-04&granularity=week&category=TUK_TUK&result=NON_COMPLIANT&zone=centre',
    );
    expect(request.request.method).toBe('GET');
    expect(request.request.headers.has('Authorization')).toBe(true);
    request.flush({} as never);
  });

  it('never sends a zone to the anomalies endpoint', () => {
    service.getAnomalies({ from: '2026-12-01', to: '2026-12-04' }).subscribe();

    const request = http.expectOne(
      '/api/v1/analytics/anomalies/?from=2026-12-01&to=2026-12-04&page=1',
    );
    expect(request.request.params.has('zone')).toBe(false);
    request.flush({ count: 0, next: null, previous: null, results: [] });
  });

  it('requests traffic totals with the selected period', () => {
    service.getTraffic({ from: '2026-12-01', to: '2026-12-04' }).subscribe();

    const request = http.expectOne('/api/v1/analytics/traffic/?from=2026-12-01&to=2026-12-04');
    expect(request.request.method).toBe('GET');
    request.flush({
      period: { from: '2026-12-01', to: '2026-12-04' },
      limitations: [],
      observations: 2,
      tuk_count: 5,
      cyclo_count: 4,
      observed_minutes: 15,
    });
  });

  it('adds the optional zone to traffic requests and omits blank values', () => {
    service.getTraffic({ from: '2026-12-01', to: '2026-12-04' }, 'centre').subscribe();

    const request = http.expectOne(
      '/api/v1/analytics/traffic/?from=2026-12-01&to=2026-12-04&zone=centre',
    );
    request.flush({
      period: { from: '2026-12-01', to: '2026-12-04' },
      limitations: [],
      observations: 0,
      tuk_count: 0,
      cyclo_count: 0,
      observed_minutes: 0,
    });

    service.getTraffic({ from: '2026-12-01', to: '2026-12-04' }, '').subscribe();

    const blankZoneRequest = http.expectOne(
      '/api/v1/analytics/traffic/?from=2026-12-01&to=2026-12-04',
    );
    expect(blankZoneRequest.request.params.has('zone')).toBe(false);
    blankZoneRequest.flush({
      period: { from: '2026-12-01', to: '2026-12-04' },
      limitations: [],
      observations: 0,
      tuk_count: 0,
      cyclo_count: 0,
      observed_minutes: 0,
    });
  });

  it('requests inspection frequency by registered zone and vehicle type', () => {
    service
      .getInspectionFrequency({ from: '2026-12-01', to: '2026-12-04' }, ' centre ')
      .subscribe();

    const request = http.expectOne(
      '/api/v1/analytics/inspection-frequency/?from=2026-12-01&to=2026-12-04&zone=centre',
    );
    expect(request.request.method).toBe('GET');
    request.flush({
      period: { from: '2026-12-01', to: '2026-12-04' },
      limitations: [],
      zones: [
        {
          zone: 'centre',
          tuk_tuk_count: 2,
          cyclo_count: 3,
          unidentified_count: 0,
          total: 5,
        },
      ],
    });
  });

  it('requests heatmap points for the selected source', () => {
    service.getHeatmap({ from: '2026-12-01', to: '2026-12-04' }, 'traffic_counts').subscribe();

    const request = http.expectOne(
      '/api/v1/analytics/heatmap/?from=2026-12-01&to=2026-12-04&source=traffic_counts',
    );
    expect(request.request.method).toBe('GET');
    request.flush({
      period: { from: '2026-12-01', to: '2026-12-04' },
      limitations: ['Observations partielles.'],
      source: 'traffic_counts',
      features: {
        type: 'FeatureCollection',
        features: [
          {
            type: 'Feature',
            geometry: { type: 'Point', coordinates: [49.4, -18.15] },
            properties: { count: 20, tuk_tuk: 12, cyclo_pousse: 8, unknown: 0 },
          },
        ],
      },
    });
  });

  it('simulates a quota without sending a query string', () => {
    service.simulateQuota(15).subscribe();

    const request = http.expectOne('/api/v1/analytics/simulation/');
    expect(request.request.method).toBe('POST');
    expect(request.request.body).toEqual({ proposed_quota: 15 });
    request.flush({
      current_active: 12,
      proposed_quota: 15,
      difference: 3,
      limitations: ['Scénario arithmétique, pas une recommandation automatique.'],
    });
  });

  it('includes non-empty zone in quota simulation and requests AI interpretations', () => {
    service.simulateQuota(10, '  centre  ').subscribe();
    const simRequest = http.expectOne('/api/v1/analytics/simulation/');
    expect(simRequest.request.body).toEqual({ proposed_quota: 10, zone: 'centre' });
    simRequest.flush({
      zone: 'centre',
      current_active: 5,
      proposed_quota: 10,
      difference: 5,
      limitations: [],
    });

    service.interpretMobility({ from: '2026-12-01', to: '2026-12-04' }, 'centre').subscribe();
    const mobilityRequest = http.expectOne('/api/v1/ai/mobility/');
    expect(mobilityRequest.request.method).toBe('POST');
    expect(mobilityRequest.request.body).toEqual({
      from: '2026-12-01',
      to: '2026-12-04',
      zone: 'centre',
    });
    mobilityRequest.flush({
      id: 'run-1',
      agent: 'MobiPulse',
      status: 'COMPLETED',
      answer: 'Synthèse observée.',
      sources: ['get_mobility_pulse:3'],
      limitations: ['Aucune extrapolation.'],
      created_at: '2026-12-04T09:00:00Z',
    });

    service.interpretQuota(15, 'centre', { from: '2026-12-01', to: '2026-12-04' }).subscribe();
    const adviceRequest = http.expectOne('/api/v1/ai/advice/');
    expect(adviceRequest.request.method).toBe('POST');
    expect(adviceRequest.request.body).toEqual({
      proposed_quota: 15,
      zone: 'centre',
      from: '2026-12-01',
      to: '2026-12-04',
    });
    adviceRequest.flush({
      id: 'run-2',
      agent: 'MobiAdvisor',
      status: 'COMPLETED',
      answer: 'Scénario expliqué.',
      sources: ['vehicles:8'],
      limitations: ['Scénario arithmétique.'],
      created_at: '2026-12-04T09:00:00Z',
    });
  });

  it('requests driver statistics with optional zone filter', () => {
    service.getDrivers({ from: '2026-12-01', to: '2026-12-04' }, 'centre').subscribe();

    const request = http.expectOne(
      '/api/v1/analytics/drivers/?from=2026-12-01&to=2026-12-04&zone=centre',
    );
    expect(request.request.method).toBe('GET');
    request.flush({
      period: { from: '2026-12-01', to: '2026-12-04' },
      limitations: [],
      active_drivers: 6,
      assigned_drivers: 4,
      compliant: 4,
      non_compliant: 1,
      unknown: 1,
    });
  });
});
