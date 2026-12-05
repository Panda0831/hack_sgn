import { provideHttpClient, withInterceptors } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { authTokenInterceptor } from '../auth/auth-token.interceptor';
import { AuthSessionService } from '../auth/auth-session.service';
import { AnalyticsApiService } from './analytics-api.service';

describe('Dashboard trends API', () => {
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

  it('requests real fleet and inspection series for the chosen dates and zone', () => {
    let response: unknown;
    service
      .getDashboardTrends({ from: '2026-01-01', to: '2026-06-30' }, 'Centre')
      .subscribe((result) => (response = result));

    const request = http.expectOne(
      (candidate) => candidate.url === '/api/v1/analytics/dashboard-trends/',
    );
    expect(request.request.params.get('from')).toBe('2026-01-01');
    expect(request.request.params.get('to')).toBe('2026-06-30');
    expect(request.request.params.get('zone')).toBe('Centre');
    expect(request.request.headers.get('Authorization')).toBe('Bearer test-access-token');
    request.flush({ fleet: [], inspections: [] });

    expect(response).toEqual({ fleet: [], inspections: [] });
  });
});
