import { HttpClient, HttpParams } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import { Observable } from 'rxjs';

export interface NotificationItem {
  id: string;
  type: string;
  message: string;
  reference_id: string | null;
  created_at: string;
  read_at: string | null;
}

export interface NotificationPage {
  count: number;
  next: string | null;
  previous: string | null;
  results: NotificationItem[];
}

@Injectable({ providedIn: 'root' })
export class NotificationApiService {
  private readonly http = inject(HttpClient);

  list(unread = false): Observable<NotificationPage> {
    let params = new HttpParams().set('page', '1').set('page_size', '100');
    if (unread) params = params.set('unread', 'true');
    return this.http.get<NotificationPage>('/api/v1/notifications/', { params });
  }

  unreadCount(): Observable<{ count: number }> {
    return this.http.get<{ count: number }>('/api/v1/notifications/unread-count/');
  }

  read(id: string): Observable<NotificationItem> {
    return this.http.post<NotificationItem>(`/api/v1/notifications/${id}/read/`, {});
  }

  readAll(): Observable<{ updated_count: number }> {
    return this.http.post<{ updated_count: number }>('/api/v1/notifications/read-all/', {});
  }
}
