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

export type AdminUserPage = AdminUser[];
