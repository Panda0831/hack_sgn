import { HttpClient, HttpParams } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import { defer, EMPTY, expand, Observable, reduce } from 'rxjs';
import { AdminUser, AdminUserPage, AdminUserPayload } from './admin-user.models';

const USERS_API = '/api/v1/auth/admin/users';

@Injectable({ providedIn: 'root' })
export class AdminUserApiService {
  private readonly http = inject(HttpClient);

  list(search = '', status = ''): Observable<AdminUser[]> {
    return defer(() => {
      let pageNumber = 1;
      let params = new HttpParams().set('page', String(pageNumber)).set('page_size', '100');
      if (search) params = params.set('search', search);
      if (status) params = params.set('status', status);

      return this.http.get<AdminUserPage | AdminUser[]>(`${USERS_API}/`, { params }).pipe(
        expand((response) => {
          if (Array.isArray(response) || !response.next) return EMPTY;
          pageNumber += 1;
          return this.http.get<AdminUserPage | AdminUser[]>(`${USERS_API}/`, {
            params: params.set('page', String(pageNumber)),
          });
        }),
        reduce(
          (users, response) => [
            ...users,
            ...(Array.isArray(response) ? response : response.results),
          ],
          [] as AdminUser[],
        ),
      );
    });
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
