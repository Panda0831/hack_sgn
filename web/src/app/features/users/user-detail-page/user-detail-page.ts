import { Component, inject, signal } from '@angular/core';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { switchMap } from 'rxjs';
import { AdminUserApiService } from '../../../core/admin/admin-user-api.service';
import { AdminUser } from '../../../core/admin/admin-user.models';

@Component({
  selector: 'app-user-detail-page',
  imports: [RouterLink],
  templateUrl: './user-detail-page.html',
  styleUrl: './user-detail-page.css',
})
export class UserDetailPage {
  private readonly route = inject(ActivatedRoute);
  private readonly router = inject(Router);
  private readonly api = inject(AdminUserApiService);
  protected readonly user = signal<AdminUser | null>(null);

  constructor() {
    this.route.paramMap.pipe(switchMap((params) => this.api.get(params.get('id')!))).subscribe({
      next: (user) => this.user.set(user),
      error: () => void this.router.navigate(['/utilisateurs']),
    });
  }

  protected fullName(): string {
    const user = this.user();
    return user ? `${user.first_name} ${user.last_name}`.trim() || user.email : '';
  }

  protected initials(): string {
    const user = this.user();
    return user ? `${user.first_name?.[0] || ''}${user.last_name?.[0] || ''}`.toUpperCase() || user.email[0].toUpperCase() : 'A';
  }

  protected date(value: string): string {
    return new Intl.DateTimeFormat('fr-FR', { dateStyle: 'long' }).format(new Date(value));
  }
}
