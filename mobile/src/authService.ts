import * as SecureStore from 'expo-secure-store';
import { Platform } from 'react-native';

const sessionKey = 'mobi501.agent.jwt';
const accountKey = 'mobi501.agent.account';
const apiBaseUrl = (process.env.EXPO_PUBLIC_API_URL ?? '').replace(/\/+$/, '');

async function getStoredSession() {
  if (Platform.OS === 'web') {
    return globalThis.localStorage?.getItem(sessionKey) ?? null;
  }
  return SecureStore.getItemAsync(sessionKey);
}

async function setStoredSession(value: string) {
  if (Platform.OS === 'web') {
    globalThis.localStorage?.setItem(sessionKey, value);
    return;
  }
  await SecureStore.setItemAsync(sessionKey, value);
}

async function deleteStoredSession() {
  if (Platform.OS === 'web') {
    globalThis.localStorage?.removeItem(sessionKey);
    return;
  }
  await SecureStore.deleteItemAsync(sessionKey);
}

async function getStoredAccount(): Promise<AgentAccount | null> {
  const saved = Platform.OS === 'web'
    ? globalThis.localStorage?.getItem(accountKey) ?? null
    : await SecureStore.getItemAsync(accountKey);
  if (!saved) return null;
  try {
    return requireControlAgent(JSON.parse(saved) as AgentAccount);
  } catch {
    return null;
  }
}

async function setStoredAccount(account: AgentAccount) {
  if (Platform.OS === 'web') {
    globalThis.localStorage?.setItem(accountKey, JSON.stringify(account));
    return;
  }
  await SecureStore.setItemAsync(accountKey, JSON.stringify(account));
}

async function deleteStoredAccount() {
  if (Platform.OS === 'web') {
    globalThis.localStorage?.removeItem(accountKey);
    return;
  }
  await SecureStore.deleteItemAsync(accountKey);
}

export type AgentAccount = {
  id: string;
  email: string;
  role: string;
};

type TokenPair = {
  access: string;
  refresh: string;
};

type ApiErrorBody = {
  code?: string;
  message?: string;
  details?: Record<string, unknown>;
};

function formatApiDetails(details?: Record<string, unknown>) {
  if (!details) return '';
  return Object.entries(details)
    .map(([field, value]) => {
      const message = Array.isArray(value) ? value.join(', ') : String(value);
      return `${field}: ${message}`;
    })
    .join(' · ');
}

export class AuthRequestError extends Error {
  constructor(
    message: string,
    readonly status: number | null,
  ) {
    super(message);
    this.name = 'AuthRequestError';
  }
}

export function isApiConfigured() {
  return apiBaseUrl.length > 0;
}

async function requestJson<T>(path: string, init: RequestInit = {}): Promise<T> {
  if (!apiBaseUrl) {
    throw new AuthRequestError('Configure EXPO_PUBLIC_API_URL pour joindre le backend.', null);
  }

  let response: Response;
  try {
    response = await fetch(`${apiBaseUrl}/${path}`, {
      ...init,
      headers: {
        Accept: 'application/json',
        ...(init.body && !(typeof FormData !== 'undefined' && init.body instanceof FormData)
          ? { 'Content-Type': 'application/json' }
          : {}),
        ...init.headers,
      },
    });
  } catch {
    throw new AuthRequestError('Backend injoignable. Vérifie l’adresse API et le réseau du téléphone.', null);
  }

  const payload = (await response.json().catch(() => null)) as T | ApiErrorBody | null;
  if (!response.ok) {
    const errorBody = payload as ApiErrorBody | null;
    const details = formatApiDetails(errorBody?.details);
    const message = errorBody?.message ?? 'La requête n’a pas abouti.';
    throw new AuthRequestError(details ? `${message} · ${details}` : message, response.status);
  }
  return payload as T;
}

async function fetchAccount(access: string) {
  return requestJson<AgentAccount>('auth/me/', {
    headers: { Authorization: `Bearer ${access}` },
  });
}

function requireControlAgent(account: AgentAccount) {
  if (account.role !== 'POLICE') {
    throw new AuthRequestError('Ce compte n’a pas le rôle « Agent de contrôle ».', 403);
  }
  return account;
}

function explainAuthError(error: unknown, phase: 'login' | 'restore') {
  if (!(error instanceof AuthRequestError)) {
    return 'Une erreur inattendue est survenue. Réessaie.';
  }

  if (error.status === 401) {
    return phase === 'login'
      ? 'E-mail ou mot de passe incorrect.'
      : 'La session a expiré. Connecte-toi à nouveau.';
  }
  if (error.status === 403) return error.message;
  if (error.status === 429) return 'Trop de tentatives. Attends un peu avant de réessayer.';
  if (error.status === 503) return 'Le service de connexion est momentanément indisponible.';
  if (error.status === 400) return 'Vérifie les champs saisis puis réessaie.';
  if (error.status === null) return error.message;
  return 'La connexion a échoué. Réessaie dans quelques instants.';
}

export async function loginControlAgent(email: string, password: string) {
  try {
    const tokens = await requestJson<TokenPair>('auth/login/', {
      method: 'POST',
      body: JSON.stringify({ email: email.trim(), password }),
    });
    const account = requireControlAgent(await fetchAccount(tokens.access));
    await setStoredSession(JSON.stringify(tokens));
    await setStoredAccount(account);
    return account;
  } catch (error) {
    throw new Error(explainAuthError(error, 'login'));
  }
}

async function refreshTokenPair(refresh: string) {
  return requestJson<TokenPair>('auth/refresh/', {
    method: 'POST',
    body: JSON.stringify({ refresh }),
  });
}

export async function restoreControlAgentSession(): Promise<AgentAccount | null> {
  const savedTokens = await getStoredSession();
  if (!savedTokens) return null;

  let tokens: TokenPair;
  try {
    tokens = JSON.parse(savedTokens) as TokenPair;
    if (!tokens.access || !tokens.refresh) throw new Error('Jetons incomplets');
  } catch {
    await deleteStoredSession();
    return null;
  }

  try {
    const account = requireControlAgent(await fetchAccount(tokens.access));
    await setStoredAccount(account);
    return account;
  } catch (error) {
    if (error instanceof AuthRequestError && error.status === null) {
      const cachedAccount = await getStoredAccount();
      if (cachedAccount) return cachedAccount;
    }
    if (!(error instanceof AuthRequestError) || error.status !== 401) {
      if (error instanceof AuthRequestError && error.status === 403) {
        await deleteStoredSession();
        await deleteStoredAccount();
      }
      throw new Error(explainAuthError(error, 'restore'));
    }
  }

  try {
    const renewedTokens = await refreshTokenPair(tokens.refresh);
    const account = requireControlAgent(await fetchAccount(renewedTokens.access));
    await setStoredSession(JSON.stringify(renewedTokens));
    await setStoredAccount(account);
    return account;
  } catch (error) {
    if (error instanceof AuthRequestError && error.status === null) {
      const cachedAccount = await getStoredAccount();
      if (cachedAccount) return cachedAccount;
    }
    if (error instanceof AuthRequestError && (error.status === 400 || error.status === 401 || error.status === 403)) {
      await deleteStoredSession();
      await deleteStoredAccount();
    }
    throw new Error(explainAuthError(error, 'restore'));
  }
}

export async function logoutControlAgent() {
  await Promise.all([deleteStoredSession(), deleteStoredAccount()]);
}

export async function requestControlAgentJson<T>(path: string, init: RequestInit = {}): Promise<T> {
  const savedTokens = await getStoredSession();
  if (!savedTokens) throw new AuthRequestError('Session absente.', 401);
  let tokens: TokenPair;
  try {
    tokens = JSON.parse(savedTokens) as TokenPair;
  } catch {
    await deleteStoredSession();
    throw new AuthRequestError('Session invalide.', 401);
  }

  try {
    return await requestJson<T>(path, {
      ...init,
      headers: { ...init.headers, Authorization: `Bearer ${tokens.access}` },
    });
  } catch (error) {
    if (!(error instanceof AuthRequestError) || error.status !== 401) throw error;
    const renewed = await refreshTokenPair(tokens.refresh);
    await setStoredSession(JSON.stringify(renewed));
    return requestJson<T>(path, {
      ...init,
      headers: { ...init.headers, Authorization: `Bearer ${renewed.access}` },
    });
  }
}
