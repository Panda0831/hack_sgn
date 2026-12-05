import { HttpErrorResponse } from '@angular/common/http';
import { Component, computed, inject, OnDestroy, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { catchError, finalize, forkJoin, map, Observable, of, switchMap, throwError } from 'rxjs';
import { AuthSessionService } from '../../../core/auth/auth-session.service';
import {
  DriverProfile,
  OwnerProfile,
  QRCode,
  RegistryDocument,
  Vehicle,
} from '../../../core/admin/registry-api.models';
import { RegistryApiService } from '../../../core/admin/registry-api.service';

interface DocumentFollowUp extends RegistryDocument {
  daysRemaining: number;
  contactName: string;
  phone: string;
  targetLabel: string;
  qrTargetType: 'driver' | 'vehicle' | null;
  qrTargetId: string | null;
}

interface QrRefreshTarget {
  id: string;
  kind: 'driver' | 'vehicle';
  label: string;
}

interface QrRefreshResult extends QrRefreshTarget {
  imageUrl: string | null;
  unavailable: boolean;
  errorMessage: string | null;
  issued: boolean;
}

@Component({
  selector: 'app-compliance-page',
  imports: [RouterLink],
  templateUrl: './compliance-page.html',
  styleUrl: './compliance-page.css',
})
export class CompliancePage implements OnDestroy {
  private readonly api = inject(RegistryApiService);
  private readonly session = inject(AuthSessionService);

  protected readonly drivers = signal<DriverProfile[]>([]);
  protected readonly owners = signal<OwnerProfile[]>([]);
  protected readonly vehicles = signal<Vehicle[]>([]);
  protected readonly documents = signal<RegistryDocument[]>([]);
  protected readonly loading = signal(true);
  protected readonly error = signal<string | null>(null);
  protected readonly notice = signal<string | null>(null);
  protected readonly canManage = computed(() => this.session.account?.role === 'ADMIN');
  protected readonly expiringDocuments = computed(() => {
    const activeDocuments = this.documents().filter((document) => document.status === 'ACTIVE');
    return activeDocuments
      .filter((document) => !this.hasNewerDocument(document, activeDocuments))
      .map((document) => this.followUp(document))
      .filter((document): document is DocumentFollowUp => document !== null)
      .filter((document) => document.daysRemaining <= 30)
      .sort((left, right) => left.daysRemaining - right.daysRemaining);
  });
  protected readonly expiredDocuments = computed(() =>
    this.expiringDocuments().filter((document) => document.daysRemaining < 0),
  );
  protected readonly dueSoonDocuments = computed(() =>
    this.expiringDocuments().filter((document) => document.daysRemaining >= 0),
  );
  protected readonly nonCompliantDrivers = computed(() =>
    this.drivers().filter((driver) => driver.status === 'ACTIVE' && !driver.is_compliant),
  );
  protected readonly nonCompliantVehicles = computed(() =>
    this.vehicles().filter(
      (vehicle) => vehicle.status === 'ACTIVE' && vehicle.is_compliant === false,
    ),
  );
  protected readonly unknownVehicles = computed(() =>
    this.vehicles().filter(
      (vehicle) => vehicle.status === 'ACTIVE' && vehicle.is_compliant === null,
    ),
  );
  protected readonly simulatedMessages = signal<Record<string, string>>({});
  protected readonly renewalDocumentId = signal<string | null>(null);
  protected readonly renewalExpiry = signal('');
  protected readonly renewalFile = signal<File | null>(null);
  protected readonly pendingDocumentId = signal<string | null>(null);
  protected readonly pendingQrId = signal<string | null>(null);
  protected readonly revokedQrTargetIds = signal<string[]>([]);
  protected readonly qrRefreshResults = signal<QrRefreshResult[]>([]);

  constructor() {
    this.load();
  }

  ngOnDestroy(): void {
    this.clearQrRefreshResults();
  }

  protected load(): void {
    this.loading.set(true);
    this.error.set(null);
    forkJoin({
      drivers: this.api.drivers(),
      owners: this.api.owners(),
      vehicles: this.api.vehicles(),
      documents: this.api.documents(),
    })
      .pipe(finalize(() => this.loading.set(false)))
      .subscribe({
        next: (result) => {
          this.drivers.set(result.drivers);
          this.owners.set(result.owners);
          this.vehicles.set(result.vehicles);
          this.documents.set(result.documents);
        },
        error: (error: unknown) => this.error.set(this.errorMessage(error)),
      });
  }

  protected fullName(firstName: string, lastName: string): string {
    return `${firstName} ${lastName}`.trim();
  }

  protected documentLabel(type: string): string {
    return type.replaceAll('_', ' ').toLocaleLowerCase('fr-FR');
  }

  protected expiryLabel(document: DocumentFollowUp): string {
    if (document.daysRemaining < 0) {
      const days = Math.abs(document.daysRemaining);
      return `Expiré depuis ${days} jour${days === 1 ? '' : 's'}`;
    }
    if (document.daysRemaining === 0) return 'Expire aujourd’hui';
    return `Expire dans ${document.daysRemaining} jour${document.daysRemaining === 1 ? '' : 's'}`;
  }

  protected messageFor(document: DocumentFollowUp): string {
    const deadline =
      document.daysRemaining < 0
        ? `a expiré le ${this.formatDate(document.expires_on)}`
        : `expire le ${this.formatDate(document.expires_on)}`;
    return `Bonjour ${document.contactName}, votre document ${this.documentLabel(document.type)} ${deadline}. Merci de transmettre le justificatif renouvelé à l’administration Mobi’501.`;
  }

  protected simulateMessage(document: DocumentFollowUp): void {
    if (!document.phone.trim() || !this.canManage()) return;
    this.simulatedMessages.update((messages) => ({
      ...messages,
      [document.id]: new Date().toISOString(),
    }));
  }

  protected qrWasRevoked(document: DocumentFollowUp): boolean {
    return !!document.qrTargetId && this.revokedQrTargetIds().includes(document.qrTargetId);
  }

  protected openRenewal(document: DocumentFollowUp): void {
    if (!this.canManage()) return;
    this.renewalDocumentId.set(document.id);
    this.renewalExpiry.set(this.tomorrow());
    this.renewalFile.set(null);
    this.error.set(null);
    this.notice.set(null);
  }

  protected closeRenewal(): void {
    this.renewalDocumentId.set(null);
    this.renewalExpiry.set('');
    this.renewalFile.set(null);
  }

  protected setRenewalExpiry(event: Event): void {
    this.renewalExpiry.set((event.target as HTMLInputElement).value);
  }

  protected setRenewalFile(event: Event): void {
    this.renewalFile.set((event.target as HTMLInputElement).files?.[0] ?? null);
  }

  protected renewalReady(): boolean {
    return (
      !!this.renewalFile() &&
      !!this.renewalExpiry() &&
      this.renewalExpiry() >= this.today() &&
      this.canManage()
    );
  }

  protected minimumExpiryDate(): string {
    return this.today();
  }

  protected saveRenewal(document: DocumentFollowUp): void {
    const file = this.renewalFile();
    const expiresOn = this.renewalExpiry();
    if (!file || !expiresOn || expiresOn < this.today() || !this.canManage()) return;

    const payload = {
      type: document.type,
      expires_on: expiresOn,
      file,
      ...(document.driver_id ? { driver_id: document.driver_id } : {}),
      ...(document.vehicle_id ? { vehicle_id: document.vehicle_id } : {}),
      ...(document.owner_id ? { owner_id: document.owner_id } : {}),
    };
    this.error.set(null);
    this.notice.set(null);
    this.pendingDocumentId.set(document.id);
    this.api.createDocument(payload).subscribe({
      next: (uploaded) => {
        this.api
          .validateDocument(uploaded.id, 'APPROVE')
          .pipe(finalize(() => this.pendingDocumentId.set(null)))
          .subscribe({
            next: () => {
              this.closeRenewal();
              this.load();
              this.notice.set('Le justificatif renouvelé a été validé.');
              this.refreshQrForDocument(document);
            },
            error: (error: unknown) => {
              this.load();
              this.error.set(
                `Le justificatif a été déposé, mais sa validation a échoué. Référence : ${uploaded.id}. ${this.errorMessage(error)}`,
              );
            },
          });
      },
      error: (error: unknown) => {
        this.pendingDocumentId.set(null);
        this.error.set(this.errorMessage(error, 'Dépôt du justificatif impossible.'));
      },
    });
  }

  protected revokeQr(document: DocumentFollowUp): void {
    if (
      !this.canManage() ||
      document.daysRemaining >= 0 ||
      !document.qrTargetId ||
      !document.qrTargetType
    ) {
      return;
    }
    const reason = window.prompt(
      'Vérifiez qu’aucune réponse n’a été reçue. Indiquez le motif de révocation du QR.',
    )?.trim();
    if (!reason) return;
    if (!window.confirm('Révoquer maintenant le QR associé ? Cette action est irréversible.')) {
      return;
    }

    this.error.set(null);
    this.pendingQrId.set(document.id);
    const qrRequest =
      document.qrTargetType === 'driver'
        ? this.api.driverQr(document.qrTargetId)
        : this.api.vehicleQr(document.qrTargetId);
    qrRequest
      .pipe(
        switchMap((qr) => this.api.revokeQr(qr.id, reason)),
        finalize(() => this.pendingQrId.set(null)),
      )
      .subscribe({
        next: () => {
          this.revokedQrTargetIds.update((ids) =>
            ids.includes(document.qrTargetId!) ? ids : [...ids, document.qrTargetId!],
          );
          this.clearQrRefreshResults();
          this.notice.set('Le QR a été révoqué.');
        },
        error: (error: unknown) =>
          this.error.set(this.errorMessage(error, 'Révocation du QR impossible.')),
      });
  }

  protected documentTarget(document: RegistryDocument): string {
    if (document.vehicle_id) {
      const vehicle = this.vehicles().find((item) => item.id === document.vehicle_id);
      return vehicle
        ? `${vehicle.registration_number} · ${vehicle.type === 'TUK_TUK' ? 'Tuk-tuk' : 'Cyclo-pousse'}`
        : document.vehicle_id;
    }
    if (document.driver_id) {
      const driver = this.drivers().find((item) => item.id === document.driver_id);
      return driver ? this.fullName(driver.first_name, driver.last_name) : document.driver_id;
    }
    if (document.owner_id) {
      const owner = this.owners().find((item) => item.id === document.owner_id);
      return owner ? this.fullName(owner.first_name, owner.last_name) : document.owner_id;
    }
    return '—';
  }

  protected ownerLabel(ownerId: string): string {
    const owner = this.owners().find((item) => item.id === ownerId);
    return owner ? this.fullName(owner.first_name, owner.last_name) : 'Propriétaire inconnu';
  }

  private followUp(document: RegistryDocument): DocumentFollowUp | null {
    const daysRemaining = this.daysUntil(document.expires_on);
    let contactName = '';
    let phone = '';
    let targetLabel = '';
    let qrTargetType: 'driver' | 'vehicle' | null = null;
    let qrTargetId: string | null = null;

    if (document.driver_id) {
      const driver = this.drivers().find((item) => item.id === document.driver_id);
      if (!driver) return null;
      contactName = this.fullName(driver.first_name, driver.last_name);
      phone = driver.phone;
      targetLabel = `Chauffeur · ${contactName}`;
      qrTargetType = 'driver';
      qrTargetId = driver.id;
    } else if (document.vehicle_id) {
      const vehicle = this.vehicles().find((item) => item.id === document.vehicle_id);
      if (!vehicle) return null;
      const owner = this.owners().find((item) => item.id === vehicle.owner_id);
      if (!owner) return null;
      contactName = this.fullName(owner.first_name, owner.last_name);
      phone = owner.phone;
      targetLabel = `Propriétaire · ${contactName} · ${vehicle.registration_number}`;
      qrTargetType = 'vehicle';
      qrTargetId = vehicle.id;
    } else if (document.owner_id) {
      const owner = this.owners().find((item) => item.id === document.owner_id);
      if (!owner) return null;
      contactName = this.fullName(owner.first_name, owner.last_name);
      phone = owner.phone;
      targetLabel = `Propriétaire · ${contactName}`;
    } else {
      return null;
    }

    return {
      ...document,
      daysRemaining,
      contactName,
      phone,
      targetLabel,
      qrTargetType,
      qrTargetId,
    };
  }

  private hasNewerDocument(
    document: RegistryDocument,
    activeDocuments: RegistryDocument[],
  ): boolean {
    const targetKey = this.documentTargetKey(document);
    if (!targetKey) return false;
    return activeDocuments.some((candidate) => {
      return (
        candidate.id !== document.id &&
        candidate.type === document.type &&
        this.documentTargetKey(candidate) === targetKey &&
        candidate.expires_on > document.expires_on
      );
    });
  }

  private documentTargetKey(document: RegistryDocument): string | null {
    if (document.driver_id) return `driver:${document.driver_id}`;
    if (document.vehicle_id) return `vehicle:${document.vehicle_id}`;
    if (document.owner_id) return `owner:${document.owner_id}`;
    return null;
  }

  private refreshQrForDocument(document: RegistryDocument): void {
    const targets = this.qrTargets(document);
    if (!targets.length) {
      this.notice.set('Le justificatif est validé. Aucun QR de véhicule ou de chauffeur n’est lié à ce dossier.');
      return;
    }

    this.clearQrRefreshResults();
    forkJoin(
      targets.map((target) =>
        this.qrForTarget(target)
          .pipe(
            switchMap(({ issued }) => {
              const image =
                target.kind === 'driver'
                  ? this.api.driverQrImage(target.id)
                  : this.api.vehicleQrImage(target.id);
              return image.pipe(map((blob) => ({ blob, issued })));
            }),
            map(({ blob, issued }) => ({
              ...target,
              imageUrl: URL.createObjectURL(blob),
              unavailable: false,
              errorMessage: null,
              issued,
            })),
          catchError((error: unknown) => {
            if (error instanceof HttpErrorResponse && error.status === 404) {
              return of({
                ...target,
                imageUrl: null,
                unavailable: true,
                errorMessage: null,
                issued: false,
              });
            }
            return of({
              ...target,
              imageUrl: null,
              unavailable: false,
              errorMessage: this.errorMessage(
                error,
                `Le QR de ${target.label} ne peut pas être rechargé.`,
              ),
              issued: false,
            });
          }),
          ),
      ),
    ).subscribe((results) => {
      this.qrRefreshResults.set(results);
      const restoredQrIds = results.filter((result) => result.imageUrl).map((result) => result.id);
      this.revokedQrTargetIds.update((ids) => ids.filter((id) => !restoredQrIds.includes(id)));
      const failed = results.filter((result) => result.errorMessage);
      if (failed.length) {
        this.error.set(`Le justificatif est enregistré. ${failed.map((result) => result.errorMessage).join(' ')}`);
      } else if (results.some((result) => result.unavailable)) {
        this.notice.set(
          `Le justificatif est validé. Aucun QR actif pour : ${results.filter((result) => result.unavailable).map((result) => result.label).join(', ')}.`,
        );
      } else {
        const reissued = results.filter((result) => result.issued);
        const reloaded = results.filter((result) => !result.issued);
        const details = [
          reloaded.length ? `rechargé${reloaded.length > 1 ? 's' : ''} : ${reloaded.map((result) => result.label).join(', ')}` : '',
          reissued.length ? `réémis : ${reissued.map((result) => result.label).join(', ')}` : '',
        ]
          .filter(Boolean)
          .join(' ; ');
        this.notice.set(`QR ${details}.`);
      }
    });
  }

  private qrForTarget(target: QrRefreshTarget): Observable<{ qr: QRCode; issued: boolean }> {
    const activeQr =
      target.kind === 'driver' ? this.api.driverQr(target.id) : this.api.vehicleQr(target.id);
    const issueQr =
      target.kind === 'driver'
        ? () => this.api.issueDriverQr(target.id)
        : () => this.api.issueVehicleQr(target.id);
    return activeQr.pipe(
      map((qr) => ({ qr, issued: false })),
      catchError((error: unknown) => {
        if (error instanceof HttpErrorResponse && error.status === 404) {
          return issueQr().pipe(map((qr) => ({ qr, issued: true })));
        }
        return throwError(() => error);
      }),
    );
  }

  private qrTargets(document: RegistryDocument): QrRefreshTarget[] {
    if (document.driver_id) {
      const driver = this.drivers().find((item) => item.id === document.driver_id);
      return driver ? [{ id: driver.id, kind: 'driver', label: this.fullName(driver.first_name, driver.last_name) }] : [];
    }
    if (document.vehicle_id) {
      const vehicle = this.vehicles().find((item) => item.id === document.vehicle_id);
      return vehicle ? [{ id: vehicle.id, kind: 'vehicle', label: vehicle.registration_number }] : [];
    }
    if (document.owner_id) {
      return this.vehicles()
        .filter((vehicle) => vehicle.owner_id === document.owner_id && vehicle.status === 'ACTIVE')
        .map((vehicle) => ({
          id: vehicle.id,
          kind: 'vehicle' as const,
          label: vehicle.registration_number,
        }));
    }
    return [];
  }

  private clearQrRefreshResults(): void {
    for (const result of this.qrRefreshResults()) {
      if (result.imageUrl) URL.revokeObjectURL(result.imageUrl);
    }
    this.qrRefreshResults.set([]);
  }

  private daysUntil(date: string): number {
    const expiry = Date.parse(`${date}T00:00:00Z`);
    const today = Date.parse(`${this.today()}T00:00:00Z`);
    return Math.round((expiry - today) / 86_400_000);
  }

  private today(): string {
    const now = new Date();
    const month = String(now.getMonth() + 1).padStart(2, '0');
    const day = String(now.getDate()).padStart(2, '0');
    return `${now.getFullYear()}-${month}-${day}`;
  }

  private tomorrow(): string {
    const tomorrow = new Date();
    tomorrow.setDate(tomorrow.getDate() + 365);
    const month = String(tomorrow.getMonth() + 1).padStart(2, '0');
    const day = String(tomorrow.getDate()).padStart(2, '0');
    return `${tomorrow.getFullYear()}-${month}-${day}`;
  }

  private formatDate(value: string): string {
    return new Intl.DateTimeFormat('fr-FR', { dateStyle: 'medium' }).format(
      new Date(`${value}T00:00:00`),
    );
  }

  private errorMessage(error: unknown, fallback = 'Impossible de charger les données de conformité.'): string {
    if (!(error instanceof HttpErrorResponse)) return fallback;
    if (error.status === 401) return 'Votre session a expiré. Reconnectez-vous pour continuer.';
    if (error.status === 403) return 'Votre compte ne peut pas effectuer cette action.';
    if (error.status === 409) return 'Le dossier a changé ou la pièce ne peut plus être modifiée.';
    return fallback;
  }
}
