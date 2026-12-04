import { inject } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';
import { catchError, map, of } from 'rxjs';
import { AuthApiService } from './auth-api.service';
import { AuthSessionService } from './auth-session.service';

const WORKSPACE_ROLES = new Set(['ADMIN', 'MUNICIPAL_AGENT', 'DECISION_MAKER']);

export const municipalWorkspaceGuard: CanActivateFn = () => {
  const authApi = inject(AuthApiService);
  const session = inject(AuthSessionService);
  const router = inject(Router);

  if (!session.accessToken) return router.createUrlTree(['/connexion']);

  return authApi.getCurrentAccount().pipe(
    map((account) => {
      if (!WORKSPACE_ROLES.has(account.role)) {
        session.clear();
        return router.createUrlTree(['/connexion']);
      }
      session.setAccount(account);
      return true;
    }),
    catchError(() => {
      session.clear();
      return of(router.createUrlTree(['/connexion']));
    }),
  );
};
