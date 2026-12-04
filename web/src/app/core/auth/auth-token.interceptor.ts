import { HttpInterceptorFn } from '@angular/common/http';
import { inject } from '@angular/core';
import { AuthSessionService } from './auth-session.service';

export const authTokenInterceptor: HttpInterceptorFn = (request, next) => {
  if (!request.url.startsWith('/api/v1/')) {
    return next(request);
  }

  const isPublicAuthRequest =
    request.url.includes('/auth/login/') || request.url.includes('/auth/refresh/');
  const accessToken = inject(AuthSessionService).accessToken;

  if (isPublicAuthRequest || !accessToken) {
    return next(request);
  }

  return next(
    request.clone({
      setHeaders: { Authorization: `Bearer ${accessToken}` },
    }),
  );
};
