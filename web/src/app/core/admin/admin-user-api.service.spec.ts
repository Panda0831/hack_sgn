import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { AdminUserApiService } from './admin-user-api.service';
import { AdminUser } from './admin-user.models';

describe('AdminUserApiService', () => {
  let service: AdminUserApiService;
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    service = TestBed.inject(AdminUserApiService);
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => http.verify());

  it('loads every persisted admin account across API pages with the active filters', () => {
    let result: AdminUser[] = [];
    service.list('admin@example.test', 'active').subscribe((users) => (result = users));

    const firstPage = http.expectOne(
      (request) => request.url === '/api/v1/auth/admin/users/',
    );
    expect(firstPage.request.params.get('page')).toBe('1');
    expect(firstPage.request.params.get('page_size')).toBe('100');
    expect(firstPage.request.params.get('search')).toBe('admin@example.test');
    expect(firstPage.request.params.get('status')).toBe('active');
    firstPage.flush({
      count: 102,
      next: 'http://testserver/api/v1/auth/admin/users/?page=2&page_size=100',
      previous: null,
      results: Array.from({ length: 100 }, (_, index) => adminUser(index)),
    });

    const secondPage = http.expectOne(
      (request) => request.url === '/api/v1/auth/admin/users/',
    );
    expect(secondPage.request.params.get('page')).toBe('2');
    expect(secondPage.request.params.get('page_size')).toBe('100');
    expect(secondPage.request.params.get('search')).toBe('admin@example.test');
    expect(secondPage.request.params.get('status')).toBe('active');
    secondPage.flush({
      count: 102,
      next: null,
      previous: 'http://testserver/api/v1/auth/admin/users/?page=1&page_size=100',
      results: [adminUser(100), adminUser(101)],
    });

    expect(result).toHaveLength(102);
  });

  it('continues to accept an unpaginated user array response', () => {
    let result: AdminUser[] = [];
    service.list().subscribe((users) => (result = users));

    const request = http.expectOne(
      (candidate) => candidate.url === '/api/v1/auth/admin/users/',
    );
    expect(request.request.params.get('page')).toBe('1');
    expect(request.request.params.get('page_size')).toBe('100');
    request.flush([adminUser(1)]);

    expect(result).toEqual([adminUser(1)]);
  });
});

function adminUser(index: number): AdminUser {
  return {
    id: `user-${index}`,
    email: `admin-${index}@example.test`,
    first_name: 'Admin',
    last_name: String(index),
    role: 'ADMIN',
    is_active: true,
    date_joined: '2026-01-01T00:00:00Z',
  };
}
