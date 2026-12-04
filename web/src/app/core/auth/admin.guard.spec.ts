import { TestBed } from '@angular/core/testing';
import {
  ActivatedRouteSnapshot,
  provideRouter,
  Router,
  RouterStateSnapshot,
  UrlTree,
} from '@angular/router';
import { firstValueFrom, isObservable, of } from 'rxjs';
import { vi } from 'vitest';
import { AuthApiService } from './auth-api.service';
import { adminGuard } from './admin.guard';
import { AuthSessionService } from './auth-session.service';

describe('adminGuard', () => {
  const account = {
    id: 'account-id',
    email: 'admin@example.test',
    role: 'ADMIN' as const,
  };
  let getCurrentAccount: ReturnType<typeof vi.fn>;
  let session: AuthSessionService;
  let router: Router;

  beforeEach(() => {
    getCurrentAccount = vi.fn().mockReturnValue(of(account));
    TestBed.configureTestingModule({
      providers: [
        provideRouter([]),
        {
          provide: AuthApiService,
          useValue: { getCurrentAccount },
        },
      ],
    });
    session = TestBed.inject(AuthSessionService);
    router = TestBed.inject(Router);
  });

  afterEach(() => session.clear());

  function runGuard() {
    return TestBed.runInInjectionContext(() =>
      adminGuard({} as ActivatedRouteSnapshot, {} as RouterStateSnapshot),
    );
  }

  it('allows an authenticated admin and stores the verified account', async () => {
    session.setTokens({ access: 'admin-token', refresh: 'refresh-token' });

    const result = runGuard();
    if (!isObservable(result)) throw new Error('Expected an account lookup.');

    await expect(firstValueFrom(result)).resolves.toBe(true);
    expect(session.account?.role).toBe('ADMIN');
  });

  it.each(['MUNICIPAL_AGENT', 'DECISION_MAKER', 'OWNER', 'DRIVER', 'POLICE'] as const)(
    'clears and redirects the %s account',
    async (role) => {
      session.setTokens({ access: 'non-admin-token', refresh: 'refresh-token' });
      getCurrentAccount.mockReturnValue(of({ ...account, role }));

      const result = runGuard();
      if (!isObservable(result)) throw new Error('Expected an account lookup.');
      const decision = await firstValueFrom(result);

      expect(decision).toBeInstanceOf(UrlTree);
      if (!(decision instanceof UrlTree)) throw new Error('Expected a login redirect.');
      expect(router.serializeUrl(decision)).toBe('/connexion');
      expect(session.accessToken).toBeNull();
    },
  );

  it('redirects visitors without a token without requesting the account', () => {
    const result = runGuard();

    expect(result).toBeInstanceOf(UrlTree);
    if (!(result instanceof UrlTree)) throw new Error('Expected a login redirect.');
    expect(router.serializeUrl(result)).toBe('/connexion');
    expect(getCurrentAccount).not.toHaveBeenCalled();
  });
});
