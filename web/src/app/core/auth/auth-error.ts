import { HttpErrorResponse } from '@angular/common/http';
import { AdminAccessDeniedError, WorkspaceAccessDeniedError } from './auth-api.service';
import { ApiErrorBody } from './auth.models';

export function authFieldError(error: unknown, field: string): string | null {
  if (!(error instanceof HttpErrorResponse)) {
    return null;
  }

  const body = error.error as ApiErrorBody | null;
  const detail = body?.details?.[field];
  if (typeof detail === 'string') {
    return detail;
  }
  if (Array.isArray(detail)) {
    return detail.filter((item): item is string => typeof item === 'string').join(' ');
  }
  return null;
}

export function authErrorMessage(
  error: unknown,
  operation: 'login',
): string {
  if (error instanceof AdminAccessDeniedError) {
    return 'Ce compte est réservé à un autre espace. Seuls les administrateurs peuvent se connecter ici.';
  }
  if (error instanceof WorkspaceAccessDeniedError) {
    return 'Cet espace est réservé aux comptes administrateur, agent municipal et décideur municipal.';
  }
  if (!(error instanceof HttpErrorResponse)) {
    return 'Une erreur inattendue est survenue. Réessayez.';
  }

  if (error.status === 0) {
    return 'Le serveur est injoignable. Vérifiez votre connexion et réessayez.';
  }
  if (error.status === 401 && operation === 'login') {
    return 'Adresse e-mail ou mot de passe incorrect.';
  }
  if (error.status === 403) {
    return 'Impossible de vérifier les droits administrateur de ce compte.';
  }
  if (error.status === 429) {
    return 'Trop de tentatives. Patientez un instant avant de réessayer.';
  }
  if (error.status >= 500) {
    return 'Le service rencontre un problème. Réessayez dans quelques instants.';
  }

  const body = error.error as ApiErrorBody | null;
  return body?.message ?? 'La demande n’a pas pu aboutir. Vérifiez les informations saisies.';
}
