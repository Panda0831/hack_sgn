import { isPlatformBrowser } from '@angular/common';
import { inject, Injectable, PLATFORM_ID } from '@angular/core';
import { TokenPair } from './auth.models';

const ACCESS_TOKEN_KEY = 'mobi501.access';
const REFRESH_TOKEN_KEY = 'mobi501.refresh';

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

  clear(): void {
    const storage = this.storage;
    storage?.removeItem(ACCESS_TOKEN_KEY);
    storage?.removeItem(REFRESH_TOKEN_KEY);
  }

  private get storage(): Storage | null {
    return isPlatformBrowser(this.platformId) ? window.sessionStorage : null;
  }
}
