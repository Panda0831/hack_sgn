export interface AdminUser {
  id: string;
  email: string;
  first_name: string;
  last_name: string;
  role: 'ADMIN';
  is_active: boolean;
  date_joined: string;
}

export interface AdminUserPayload {
  email?: string;
  password?: string;
  first_name?: string;
  last_name?: string;
  is_active?: boolean;
}

export interface AdminUserPage {
  count: number;
  next: string | null;
  previous: string | null;
  results: AdminUser[];
}
