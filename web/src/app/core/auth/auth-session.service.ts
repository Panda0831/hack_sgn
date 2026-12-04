import { isPlatformBrowser } from '@angular/common';
import { inject, Injectable, PLATFORM_ID } from '@angular/core';
import { Account, TokenPair } from './auth.models';

const ACCESS_TOKEN_KEY = 'mobi501.access';
const REFRESH_TOKEN_KEY = 'mobi501.refresh';
const ACCOUNT_KEY = 'mobi501.account';

@Injectable({ providedIn: 'root' })
export class AuthSessionService {
  private readonly platformId = inject(PLATFORM_ID);

  get accessToken(): string | null {
    return this.storage?.getItem(ACCESS_TOKEN_KEY) ?? null;
  }

  setTokens(tokens: TokenPair): void {
    const storage = this.storage;
    storage?.setItem(ACCESS_TOKEN_KEY, tokens.access);
    storage?.setItem(REFRESH_TOKEN_KEY, tokens.refresh);
  }

  setAccount(account: Account): void {
    this.storage?.setItem(ACCOUNT_KEY, JSON.stringify(account));
  }

  get account(): Account | null {
    const value = this.storage?.getItem(ACCOUNT_KEY);
    if (!value) return null;
    try {
      return JSON.parse(value) as Account;
    } catch {
      return null;
    }
  }

  clear(): void {
    const storage = this.storage;
    storage?.removeItem(ACCESS_TOKEN_KEY);
    storage?.removeItem(REFRESH_TOKEN_KEY);
    storage?.removeItem(ACCOUNT_KEY);
  }

  private get storage(): Storage | null {
    return isPlatformBrowser(this.platformId) ? window.sessionStorage : null;
  }
}
