import { HttpClient, HttpParams } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import { map, Observable } from 'rxjs';
import { AdminUser, AdminUserPayload } from './admin-user.models';

const USERS_API = '/api/v1/auth/admin/users';

@Injectable({ providedIn: 'root' })
export class AdminUserApiService {
  private readonly http = inject(HttpClient);

  list(search = '', status = ''): Observable<AdminUser[]> {
    let params = new HttpParams();
    if (search) params = params.set('search', search);
    if (status) params = params.set('status', status);
    return this.http.get<{ count: number; results: AdminUser[] } | AdminUser[]>(`${USERS_API}/`, { params }).pipe(
      map((response) => Array.isArray(response) ? response : response.results ?? []),
    );
  }

  get(id: string): Observable<AdminUser> {
    return this.http.get<AdminUser>(`${USERS_API}/${id}/`);
  }

  create(payload: AdminUserPayload): Observable<AdminUser> {
    return this.http.post<AdminUser>(`${USERS_API}/`, payload);
  }

  update(id: string, payload: AdminUserPayload): Observable<AdminUser> {
    return this.http.patch<AdminUser>(`${USERS_API}/${id}/`, payload);
  }

  delete(id: string): Observable<void> {
    return this.http.delete<void>(`${USERS_API}/${id}/`);
  }
}
