import { HttpClient } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import { Observable, switchMap, tap, throwError, catchError } from 'rxjs';
import { Account, LoginCredentials, TokenPair } from './auth.models';
import { AuthSessionService } from './auth-session.service';

const AUTH_API = '/api/v1/auth';

export class AdminAccessDeniedError extends Error {
  constructor() {
    super('Ce compte n’a pas accès à l’espace administrateur.');
    this.name = 'AdminAccessDeniedError';
  }
}

export class WorkspaceAccessDeniedError extends Error {
  constructor() {
    super('Ce compte n’a pas accès à l’espace municipal.');
    this.name = 'WorkspaceAccessDeniedError';
  }
}

const MUNICIPAL_WORKSPACE_ROLES = new Set(['ADMIN', 'MUNICIPAL_AGENT', 'DECISION_MAKER']);

@Injectable({ providedIn: 'root' })
export class AuthApiService {
  private readonly http = inject(HttpClient);
  private readonly session = inject(AuthSessionService);

  getCurrentAccount(): Observable<Account> {
    return this.http.get<Account>(`${AUTH_API}/me/`);
  }

  authenticateAdmin(credentials: LoginCredentials): Observable<Account> {
    return this.authenticate(credentials, (account) => {
      if (account.role !== 'ADMIN') throw new AdminAccessDeniedError();
    });
  }

  authenticateMunicipalWorkspace(credentials: LoginCredentials): Observable<Account> {
    return this.authenticate(credentials, (account) => {
      if (!MUNICIPAL_WORKSPACE_ROLES.has(account.role)) {
        throw new WorkspaceAccessDeniedError();
      }
    });
  }

  private authenticate(credentials: LoginCredentials, authorize: (account: Account) => void): Observable<Account> {
    return this.http
      .post<TokenPair>(`${AUTH_API}/login/`, credentials)
      .pipe(
        tap((tokens) => this.session.setTokens(tokens)),
        switchMap(() => this.http.get<Account>(`${AUTH_API}/me/`)),
        tap((account) => {
          authorize(account);
          this.session.setAccount(account);
        }),
        catchError((error: unknown) => {
          this.session.clear();
          return throwError(() => error);
        }),
      );
  }
}
