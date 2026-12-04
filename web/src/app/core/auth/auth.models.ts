export type AccountRole =
  | 'OWNER'
  | 'DRIVER'
  | 'MUNICIPAL_AGENT'
  | 'POLICE'
  | 'DECISION_MAKER'
  | 'ADMIN';

export interface Account {
  id: string;
  email: string;
  role: AccountRole;
  first_name?: string;
  last_name?: string;
}

export interface TokenPair {
  access: string;
  refresh: string;
}

export interface LoginCredentials {
  email: string;
  password: string;
}

export interface ApiErrorBody {
  code?: string;
  message?: string;
  details?: Record<string, unknown>;
}
