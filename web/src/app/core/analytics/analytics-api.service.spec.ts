import { provideHttpClient, withInterceptors } from '@angular/common/http';
import {
  HttpTestingController,
  provideHttpClientTesting,
} from '@angular/common/http/testing';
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

    const request = http.expectOne(
      '/api/v1/analytics/overview/?from=2026-12-01&to=2026-12-04',
    );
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

  it('requests the first anomalies page without unsupported filters', () => {
    service.getAnomalies({ from: '2026-12-01', to: '2026-12-04' }).subscribe();

    const request = http.expectOne(
      '/api/v1/analytics/anomalies/?from=2026-12-01&to=2026-12-04&page=1',
    );
    expect(request.request.method).toBe('GET');
    request.flush({ count: 0, next: null, previous: null, results: [] });
  });

  it('requests traffic totals with the selected period', () => {
    service.getTraffic({ from: '2026-12-01', to: '2026-12-04' }).subscribe();

    const request = http.expectOne(
      '/api/v1/analytics/traffic/?from=2026-12-01&to=2026-12-04',
    );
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
});
