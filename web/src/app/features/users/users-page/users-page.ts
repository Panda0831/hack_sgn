import { Component, computed, HostListener, inject, signal } from '@angular/core';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { finalize } from 'rxjs';
import { AdminUserApiService } from '../../../core/admin/admin-user-api.service';
import { AdminUser } from '../../../core/admin/admin-user.models';
import { UsersPageHeader } from '../components/users-page-header/users-page-header';

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null;
}

@Component({
  selector: 'app-users-page',
  imports: [ReactiveFormsModule, RouterLink, UsersPageHeader],
  templateUrl: './users-page.html',
  styleUrl: './users-page.css',
})
export class UsersPage {
  private readonly api = inject(AdminUserApiService);
  private readonly route = inject(ActivatedRoute);
  private readonly router = inject(Router);
  protected readonly users = signal<AdminUser[]>([]);
  protected readonly loading = signal(true);
  protected readonly loadFailed = signal(false);
  protected readonly modalOpen = signal(false);
  protected readonly editing = signal<AdminUser | null>(null);
  protected readonly pending = signal(false);
  protected readonly error = signal<string | null>(null);
  protected readonly search = signal('');
  protected readonly status = signal('');
  protected readonly pendingUserId = signal<string | null>(null);
  protected readonly count = computed(() => this.users().length);
  private loadRequestId = 0;

  protected readonly form = new FormGroup({
    first_name: new FormControl('', { nonNullable: true }),
    last_name: new FormControl('', { nonNullable: true }),
    email: new FormControl('', { nonNullable: true, validators: [Validators.required, Validators.email] }),
    password: new FormControl('', { nonNullable: true }),
    is_active: new FormControl(true, { nonNullable: true }),
  });

  constructor() {
    this.route.queryParamMap.subscribe((params) => {
      const search = params.get('search') ?? '';
      if (search !== this.search()) {
        this.search.set(search);
        this.load();
      } else if (this.loadRequestId === 0) {
        this.load();
      }
    });
  }

  protected load(): void {
    const requestId = ++this.loadRequestId;
    this.loading.set(true);
    this.loadFailed.set(false);
    this.api.list(this.search(), this.status()).pipe(finalize(() => {
      if (requestId === this.loadRequestId) this.loading.set(false);
    })).subscribe({
      next: (users) => {
        if (requestId === this.loadRequestId) {
          this.users.set(users);
          this.error.set(null);
          this.loadFailed.set(false);
        }
      },
      error: (error: unknown) => {
        if (requestId === this.loadRequestId) {
          this.error.set(this.errorMessage(error, 'Impossible de charger les utilisateurs.'));
          this.loadFailed.set(true);
        }
      },
    });
  }

  protected setSearch(event: Event): void {
    const value = (event.target as HTMLInputElement).value;
    this.search.set(value);
    void this.router.navigate([], {
      relativeTo: this.route,
      queryParams: { search: value.trim() || null },
      queryParamsHandling: 'merge',
    });
  }
  protected setStatus(event: Event): void { this.status.set((event.target as HTMLSelectElement).value); this.load(); }
  protected openCreate(): void {
    this.editing.set(null); this.error.set(null); this.loadFailed.set(false);
    this.form.controls.password.setValidators([Validators.required, Validators.minLength(8)]);
    this.form.controls.password.updateValueAndValidity();
    this.form.reset({ first_name: '', last_name: '', email: '', password: '', is_active: true });
    this.modalOpen.set(true);
  }

  protected openEdit(user: AdminUser): void {
    this.editing.set(user); this.error.set(null); this.loadFailed.set(false);
    this.form.controls.password.setValidators([Validators.minLength(8)]);
    this.form.controls.password.updateValueAndValidity();
    this.form.reset({ first_name: user.first_name, last_name: user.last_name, email: user.email, password: '', is_active: user.is_active });
    this.modalOpen.set(true);
  }

  protected closeModal(): void { if (!this.pending()) this.modalOpen.set(false); }

  @HostListener('document:keydown.escape')
  protected closeOnEscape(): void { this.closeModal(); }

  protected save(): void {
    this.form.markAllAsTouched();
    if (this.form.invalid || this.pending()) return;
    const raw = this.form.getRawValue();
    const payload = { ...raw, password: raw.password || undefined };
    this.pending.set(true); this.error.set(null);
    const request = this.editing() ? this.api.update(this.editing()!.id, payload) : this.api.create(payload);
    request.pipe(finalize(() => this.pending.set(false))).subscribe({
      next: () => { this.modalOpen.set(false); this.load(); },
      error: (error: unknown) => this.error.set(this.errorMessage(error, 'Impossible d’enregistrer l’utilisateur.')),
    });
  }

  protected toggleActive(user: AdminUser): void {
    if (this.pendingUserId()) return;
    this.pendingUserId.set(user.id);
    this.error.set(null);
    this.api.update(user.id, { is_active: !user.is_active })
      .pipe(finalize(() => this.pendingUserId.set(null)))
      .subscribe({
        next: () => this.load(),
        error: (error: unknown) => this.error.set(this.errorMessage(error, 'Impossible de modifier le statut du compte.')),
      });
  }

  protected deleteUser(user: AdminUser): void {
    if (this.pendingUserId() || !window.confirm(`Supprimer le compte ${user.email} ?`)) return;
    this.pendingUserId.set(user.id);
    this.error.set(null);
    this.api.delete(user.id).pipe(finalize(() => this.pendingUserId.set(null))).subscribe({
      next: () => this.load(),
      error: (error: unknown) => this.error.set(this.errorMessage(error, 'Suppression impossible.')),
    });
  }

  protected initials(user: AdminUser): string { return `${user.first_name?.[0] || ''}${user.last_name?.[0] || ''}`.toUpperCase() || user.email[0].toUpperCase(); }
  protected fullName(user: AdminUser): string { return `${user.first_name} ${user.last_name}`.trim() || user.email; }
  protected date(value: string): string { return new Intl.DateTimeFormat('fr-FR', { day: '2-digit', month: 'short', year: 'numeric' }).format(new Date(value)); }

  private errorMessage(error: unknown, fallback: string): string {
    if (!isRecord(error) || !('error' in error)) return fallback;
    const body = error['error'];
    if (!isRecord(body)) return fallback;
    const details = isRecord(body['details']) ? body['details'] : body;
    for (const field of ['email', 'password', 'detail']) {
      if (field in details) {
        const value = details[field];
        if (typeof value === 'string') return value;
        if (Array.isArray(value) && typeof value[0] === 'string') return value[0];
      }
    }
    return typeof body['message'] === 'string' ? body['message'] : fallback;
  }
}
