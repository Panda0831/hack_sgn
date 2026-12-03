import { Routes } from '@angular/router';

export const routes: Routes = [
  {
    path: 'connexion',
    title: 'Connexion | Mobi’501',
    loadComponent: () =>
      import('./features/auth/login-page/login-page').then(
        (component) => component.LoginPage,
      ),
  },
  {
    path: 'connexion/acces',
    title: 'Accès administrateur | Mobi’501',
    loadComponent: () =>
      import('./features/auth/access-page/access-page').then(
        (component) => component.AccessPage,
      ),
  },
  { path: '', pathMatch: 'full', redirectTo: 'connexion' },
  { path: '**', redirectTo: 'connexion' },
];
