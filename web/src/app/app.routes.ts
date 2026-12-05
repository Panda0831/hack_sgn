import { Routes } from '@angular/router';
import { adminGuard } from './core/auth/admin.guard';
import { municipalWorkspaceGuard } from './core/auth/municipal-workspace.guard';

export const routes: Routes = [
  {
    path: 'verifier/:type/:token',
    title: 'Vérification QR | Mobi’501',
    loadComponent: () =>
      import('./features/public-qr/public-qr-page').then(
        (component) => component.PublicQrPage,
      ),
  },
  {
    path: 'connexion',
    title: 'Connexion | Mobi’501',
    loadComponent: () =>
      import('./features/auth/login-page/login-page').then((component) => component.LoginPage),
  },
  {
    path: 'connexion/acces',
    title: 'Accès administrateur | Mobi’501',
    loadComponent: () =>
      import('./features/auth/access-page/access-page').then((component) => component.AccessPage),
  },
  {
    path: '',
    canActivate: [municipalWorkspaceGuard],
    loadComponent: () =>
      import('./features/users/components/user-shell/user-shell').then(
        (component) => component.UserShell,
      ),
    children: [
      {
        path: 'dashboard',
        pathMatch: 'full',
        title: 'Tableau de bord | Mobi’501',
        loadComponent: () =>
          import('./features/dashboard/dashboard-page/dashboard-page').then(
            (component) => component.DashboardPage,
          ),
      },
      {
        path: 'analyses',
        redirectTo: 'mobilite-ia',
        pathMatch: 'full',
      },
      {
        path: 'mobilite-ia/:section',
        pathMatch: 'full',
        title: 'Mobilité & IA | Mobi’501',
        loadComponent: () =>
          import('./features/dashboard/analytics-panels/analytics-panels').then(
            (component) => component.AnalyticsPanels,
          ),
      },
      {
        path: 'mobilite-ia',
        pathMatch: 'full',
        title: 'Mobilité & IA | Mobi’501',
        loadComponent: () =>
          import('./features/dashboard/analytics-panels/analytics-panels').then(
            (component) => component.AnalyticsPanels,
          ),
      },
      {
        path: 'signalements',
        pathMatch: 'full',
        title: 'Signalements | Mobi’501',
        data: { registryMode: 'reports' },
        loadComponent: () =>
          import('./features/users/registry-page/registry-page').then(
            (component) => component.RegistryPage,
          ),
      },
      {
        path: 'suivi-non-conformites',
        pathMatch: 'full',
        redirectTo: 'conformite',
      },
      {
        path: 'conformite',
        pathMatch: 'full',
        title: 'Conformité | Mobi’501',
        loadComponent: () =>
          import('./features/users/compliance-page/compliance-page').then(
            (component) => component.CompliancePage,
          ),
      },
      {
        path: 'registre',
        pathMatch: 'full',
        title: 'Registre | Mobi’501',
        loadComponent: () =>
          import('./features/users/registry-page/registry-page').then(
            (component) => component.RegistryPage,
          ),
      },
      {
        path: 'notifications',
        pathMatch: 'full',
        title: 'Notifications | Mobi’501',
        loadComponent: () =>
          import('./features/users/notifications-page/notifications-page').then(
            (component) => component.NotificationsPage,
          ),
      },
      {
        path: 'simulation-ussd',
        canActivate: [adminGuard],
        pathMatch: 'full',
        title: 'Simulateur USSD | Mobi’501',
        loadComponent: () =>
          import('./features/users/ussd-simulator-page/ussd-simulator-page').then(
            (component) => component.UssdSimulatorPage,
          ),
      },
      {
        path: 'assistance',
        pathMatch: 'full',
        title: 'Assistance IA | Mobi’501',
        loadComponent: () =>
          import('./features/users/assistance-page/assistance-page').then(
            (component) => component.AssistancePage,
          ),
      },
      {
        path: 'utilisateurs',
        canActivate: [adminGuard],
        children: [
          {
            path: '',
            pathMatch: 'full',
            title: 'Utilisateurs | Mobi’501',
            loadComponent: () =>
              import('./features/users/users-page/users-page').then(
                (component) => component.UsersPage,
              ),
          },
          {
            path: ':id',
            title: 'Détail utilisateur | Mobi’501',
            loadComponent: () =>
              import('./features/users/user-detail-page/user-detail-page').then(
                (component) => component.UserDetailPage,
              ),
          },
        ],
      },
    ],
  },
  { path: '', pathMatch: 'full', redirectTo: 'connexion' },
  { path: '**', redirectTo: 'connexion' },
];
