import { TestBed } from '@angular/core/testing';
import { provideHttpClient, withInterceptors } from '@angular/common/http';
import { provideRouter } from '@angular/router';
import { authTokenInterceptor } from './core/auth/auth-token.interceptor';
import { routes } from './app.routes';
import { App } from './app';
import { AnalyticsPanels } from './features/dashboard/analytics-panels/analytics-panels';
import { municipalWorkspaceGuard } from './core/auth/municipal-workspace.guard';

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

  it('loads Mobility & AI in the municipal workspace and preserves the old analyses URL', async () => {
    const adminShell = routes.find((route) => route.path === '');
    const analyticsRoute = adminShell?.children?.find((route) => route.path === 'mobilite-ia');
    const analysesAlias = adminShell?.children?.find((route) => route.path === 'analyses');

    expect(adminShell?.canActivate).toEqual([municipalWorkspaceGuard]);
    expect(analyticsRoute?.title).toBe('Mobilité & IA | Mobi’501');
    expect(analyticsRoute?.loadComponent).toBeDefined();
    expect(analysesAlias?.redirectTo).toBe('mobilite-ia');
    if (!analyticsRoute?.loadComponent) {
      throw new Error('La route Mobilité & IA doit charger son composant.');
    }

    await expect(analyticsRoute.loadComponent()).resolves.toBe(AnalyticsPanels);
  });
});
