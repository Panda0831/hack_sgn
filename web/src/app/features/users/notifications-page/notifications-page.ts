import { Component, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { finalize } from 'rxjs';
import { NotificationApiService, NotificationItem } from '../../../core/admin/notification-api.service';

@Component({
  selector: 'app-notifications-page',
  imports: [RouterLink],
  templateUrl: './notifications-page.html',
  styleUrl: './notifications-page.css',
})
export class NotificationsPage {
  private readonly api = inject(NotificationApiService);
  protected readonly notifications = signal<NotificationItem[]>([]);
  protected readonly loading = signal(true);
  protected readonly unreadOnly = signal(false);
  protected readonly error = signal<string | null>(null);
  protected readonly pendingId = signal<string | null>(null);

  constructor() {
    this.load();
  }

  protected load(): void {
    this.loading.set(true);
    this.error.set(null);
    this.api.list(this.unreadOnly()).pipe(finalize(() => this.loading.set(false))).subscribe({
      next: (page) => this.notifications.set(page.results),
      error: () => this.error.set('Impossible de charger les notifications.'),
    });
  }

  protected setUnread(unread: boolean): void {
    this.unreadOnly.set(unread);
    this.load();
  }

  protected read(item: NotificationItem): void {
    if (item.read_at || this.pendingId()) return;
    this.pendingId.set(item.id);
    this.api.read(item.id).pipe(finalize(() => this.pendingId.set(null))).subscribe({
      next: (updated) => {
        this.notifications.update((items) =>
          items.map((value) => (value.id === updated.id ? updated : value)),
        );
        this.api.refreshUnreadCount();
      },
      error: () => this.error.set('Impossible de marquer cette notification comme lue.'),
    });
  }

  protected readAll(): void {
    this.pendingId.set('all');
    this.api.readAll().pipe(finalize(() => this.pendingId.set(null))).subscribe({
      next: () => {
        this.load();
        this.api.refreshUnreadCount();
      },
      error: () => this.error.set('Impossible de marquer toutes les notifications comme lues.'),
    });
  }

  protected date(value: string): string {
    return new Intl.DateTimeFormat('fr-FR', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(value));
  }

  protected typeLabel(type: string): string {
    const labels: Record<string, string> = {
      AUTHORITY_REPORT_RECEIVED: 'Signalement reçu',
      AUTHORITY_REPORT_UPDATED: 'Signalement mis à jour',
      ANOMALY_DETECTED: 'Anomalie à vérifier',
      INSPECTION_CREATED: 'Contrôle effectué',
      USSD_SIMULATION: 'Simulation USSD · démonstration',
    };
    return labels[type] ?? type.replaceAll('_', ' ');
  }
}
