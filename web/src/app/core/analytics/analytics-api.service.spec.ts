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
            properties: { count: 20 },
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
});
