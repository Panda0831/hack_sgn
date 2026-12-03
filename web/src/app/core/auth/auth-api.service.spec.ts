import { provideHttpClient, withInterceptors } from '@angular/common/http';
import {
  HttpTestingController,
  provideHttpClientTesting,
} from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { AuthApiService } from './auth-api.service';
import { authTokenInterceptor } from './auth-token.interceptor';
import { AuthSessionService } from './auth-session.service';

describe('AuthApiService', () => {
  let service: AuthApiService;
  let http: HttpTestingController;
  let session: AuthSessionService;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [
        provideHttpClient(withInterceptors([authTokenInterceptor])),
        provideHttpClientTesting(),
      ],
    });
    service = TestBed.inject(AuthApiService);
    http = TestBed.inject(HttpTestingController);
    session = TestBed.inject(AuthSessionService);
  });

  afterEach(() => http.verify());

  it('stores the JWT pair and verifies the account role with Django', async () => {
    const credentials = { email: 'owner@example.test', password: 'strong-pass-501' };
    const tokens = { access: 'access-token', refresh: 'refresh-token' };
    const result = new Promise((resolve, reject) => {
      service.authenticateAdmin(credentials).subscribe({ next: resolve, error: reject });
    });

    const login = http.expectOne('/api/v1/auth/login/');
    expect(login.request.method).toBe('POST');
    expect(login.request.body).toEqual(credentials);
    login.flush(tokens);

    const profile = http.expectOne('/api/v1/auth/me/');
    expect(profile.request.method).toBe('GET');
    expect(profile.request.headers.get('Authorization')).toBe('Bearer access-token');
    profile.flush({
      id: '8f83f91c-9c70-4ea6-9a9f-20572f21b966',
      email: credentials.email,
      role: 'ADMIN',
    });

    await expect(result).resolves.toMatchObject({ role: 'ADMIN' });
    expect(session.accessToken).toBe('access-token');
  });

  it('rejects non-admin roles and clears their access token', async () => {
    const result = new Promise((resolve, reject) => {
      service
        .authenticateAdmin({ email: 'owner@example.test', password: 'strong-pass-501' })
        .subscribe({ next: resolve, error: reject });
    });

    http.expectOne('/api/v1/auth/login/').flush({
      access: 'owner-access',
      refresh: 'owner-refresh',
    });
    http.expectOne('/api/v1/auth/me/').flush({
      id: '8f83f91c-9c70-4ea6-9a9f-20572f21b966',
      email: 'owner@example.test',
      role: 'OWNER',
    });

    await expect(result).rejects.toHaveProperty('name', 'AdminAccessDeniedError');
    expect(session.accessToken).toBeNull();
  });
});
