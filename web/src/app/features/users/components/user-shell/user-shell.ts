import { Component, computed, DestroyRef, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { NavigationEnd, ActivatedRoute, Router, RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { filter, startWith, timer } from 'rxjs';
import { AuthSessionService } from '../../../../core/auth/auth-session.service';
import { NotificationApiService } from '../../../../core/admin/notification-api.service';

@Component({
  selector: 'app-user-shell',
  imports: [RouterLink, RouterLinkActive, RouterOutlet],
  templateUrl: './user-shell.html',
  styleUrl: './user-shell.css',
})
export class UserShell {
  private readonly router = inject(Router);
  private readonly route = inject(ActivatedRoute);
  private readonly session = inject(AuthSessionService);
  private readonly destroyRef = inject(DestroyRef);
  private readonly notificationApi = inject(NotificationApiService);

  protected readonly account = this.session.account;
  protected readonly isAdmin = this.session.account?.role === 'ADMIN';
  private readonly sidebarHovered = signal(false);
  private readonly sidebarPinned = signal(false);
  protected readonly sidebarExpanded = computed(() => this.sidebarHovered() || this.sidebarPinned());
  protected readonly mobileMenuOpen = signal(false);
  protected readonly profileMenuOpen = signal(false);
  protected readonly unreadCount = this.notificationApi.unreadCountValue;
  protected readonly notificationCountError = this.notificationApi.unreadCountError;
  protected readonly searchTerm = signal('');
  private searchTimer: ReturnType<typeof setTimeout> | null = null;

  constructor() {
    this.route.queryParamMap.pipe(takeUntilDestroyed(this.destroyRef)).subscribe((params) => this.searchTerm.set(params.get('search') ?? ''));
    this.router.events.pipe(
      filter((event) => event instanceof NavigationEnd),
      startWith(null),
      takeUntilDestroyed(this.destroyRef),
    ).subscribe(() => {
      this.refreshUnreadCount();
    });
    timer(15000, 15000)
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe(() => this.refreshUnreadCount());
    this.destroyRef.onDestroy(() => {
      if (this.searchTimer) clearTimeout(this.searchTimer);
    });
  }

  protected toggleMenu(): void {
    if (window.matchMedia('(max-width: 760px)').matches) {
      this.mobileMenuOpen.update((open) => !open);
      return;
    }
    this.sidebarPinned.update((pinned) => !pinned);
  }

  protected setSidebarHover(event: PointerEvent, isHovering: boolean): void {
    if (event.pointerType === 'touch' || !window.matchMedia('(hover: hover) and (min-width: 761px)').matches) return;
    this.sidebarHovered.set(isHovering);
  }

  protected closeMobileMenu(): void {
    this.mobileMenuOpen.set(false);
  }

  protected get userRoleLabel(): string {
    switch (this.account?.role) {
      case 'ADMIN': return 'Administration';
      case 'MUNICIPAL_AGENT': return 'Agent municipal';
      case 'DECISION_MAKER': return 'Décideur municipal';
      default: return 'Espace municipal';
    }
  }

  protected toggleProfileMenu(): void {
    this.profileMenuOpen.update((open) => !open);
  }

  protected closeProfileMenu(): void {
    this.profileMenuOpen.set(false);
  }

  protected refreshUnreadCount(): void {
    this.notificationApi.refreshUnreadCount();
  }

  protected setSearch(event: Event): void {
    const value = (event.target as HTMLInputElement).value;
    this.searchTerm.set(value);
    if (this.searchTimer) clearTimeout(this.searchTimer);
    this.searchTimer = setTimeout(() => {
      void this.router.navigate(['/utilisateurs'], {
        queryParams: { search: value.trim() || null },
      });
    }, 250);
  }

  protected logout(): void {
    this.session.clear();
    void this.router.navigate(['/connexion']);
  }
}
