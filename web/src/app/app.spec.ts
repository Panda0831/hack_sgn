import { TestBed } from '@angular/core/testing';
import { provideHttpClient, withInterceptors } from '@angular/common/http';
import { provideRouter } from '@angular/router';
import { authTokenInterceptor } from './core/auth/auth-token.interceptor';
import { routes } from './app.routes';
import { App } from './app';
import { AnalyticsPanels } from './features/dashboard/analytics-panels/analytics-panels';
import { adminGuard } from './core/auth/admin.guard';

describe('App', () => {
  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [App],
      providers: [
        provideHttpClient(withInterceptors([authTokenInterceptor])),
        provideRouter(routes),
      ],
    }).compileComponents();
  });

  it('should create the app', () => {
    const fixture = TestBed.createComponent(App);
    expect(fixture.componentInstance).toBeTruthy();
    expect(fixture.nativeElement.querySelector('router-outlet')).toBeTruthy();
  });

  it('loads the analytics page from the admin-protected shell route', async () => {
    const adminShell = routes.find((route) => route.path === '');
    const analysesRoute = adminShell?.children?.find((route) => route.path === 'analyses');

    expect(adminShell?.canActivate).toEqual([adminGuard]);
    expect(analysesRoute?.title).toBe('Analyses | Mobi’501');
    expect(analysesRoute?.loadComponent).toBeDefined();
    if (!analysesRoute?.loadComponent) {
      throw new Error('La route Analyses doit charger son composant.');
    }

    await expect(analysesRoute.loadComponent()).resolves.toBe(AnalyticsPanels);
  });
});
