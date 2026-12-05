import { HttpClient, HttpParams } from '@angular/common/http';
import { inject, Injectable, signal } from '@angular/core';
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

export interface UssdSimulationResult {
  notification: NotificationItem;
  recipient_name: string;
  phone_number: string;
  document_label: string;
  expires_on: string;
  days_until_expiry: number;
}

@Injectable({ providedIn: 'root' })
export class NotificationApiService {
  private readonly http = inject(HttpClient);
  readonly unreadCountValue = signal<number | null>(null);
  readonly unreadCountError = signal<string | null>(null);

  list(unread = false): Observable<NotificationPage> {
    let params = new HttpParams().set('page', '1').set('page_size', '100');
    if (unread) params = params.set('unread', 'true');
    return this.http.get<NotificationPage>('/api/v1/notifications/', { params });
  }

  unreadCount(): Observable<{ count: number }> {
    return this.http.get<{ count: number }>('/api/v1/notifications/unread-count/');
  }

  refreshUnreadCount(): void {
    this.unreadCount().subscribe({
      next: ({ count }) => {
        this.unreadCountValue.set(count);
        this.unreadCountError.set(null);
      },
      error: () => {
        this.unreadCountValue.set(null);
        this.unreadCountError.set('Compteur de notifications indisponible.');
      },
    });
  }

  read(id: string): Observable<NotificationItem> {
    return this.http.post<NotificationItem>(`/api/v1/notifications/${id}/read/`, {});
  }

  readAll(): Observable<{ updated_count: number }> {
    return this.http.post<{ updated_count: number }>('/api/v1/notifications/read-all/', {});
  }

  simulateUssdExpiry(documentId: string, daysUntilExpiry: number): Observable<UssdSimulationResult> {
    return this.http.post<UssdSimulationResult>('/api/v1/notifications/ussd-simulation/', {
      document_id: documentId,
      days_until_expiry: daysUntilExpiry,
    });
  }
}
