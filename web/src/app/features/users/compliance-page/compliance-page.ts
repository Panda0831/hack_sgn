import { HttpErrorResponse } from '@angular/common/http';
import { Component, computed, inject, OnDestroy, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { catchError, finalize, forkJoin, map, Observable, of, switchMap, throwError } from 'rxjs';
import { AuthSessionService } from '../../../core/auth/auth-session.service';
import {
  DocumentType,
  DriverProfile,
  OwnerProfile,
  QRCode,
  RegistryDocument,
  Vehicle,
} from '../../../core/admin/registry-api.models';
import { RegistryApiService } from '../../../core/admin/registry-api.service';

interface ComplianceCase {
  id: string;
  reference: string;
  name: string;
  kind: 'Chauffeur' | 'Véhicule' | 'Propriétaire';
  status: 'Non conforme' | 'À surveiller' | 'Restreint';
  reason: string;
  phone: string;
}

interface ComplianceChartBar {
  label: string;
  value: number;
  percentage: number;
  color: string;
}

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
  styleUrls: ['./compliance-page.css', './compliance-dashboard.css'],
})
export class CompliancePage implements OnDestroy {
  private readonly api = inject(RegistryApiService);
  private readonly session = inject(AuthSessionService);

  protected readonly owners = signal<OwnerProfile[]>([]);
  protected readonly drivers = signal<DriverProfile[]>([]);
  protected readonly vehicles = signal<Vehicle[]>([]);
  protected readonly documents = signal<RegistryDocument[]>([]);
  protected readonly loading = signal(true);
  protected readonly error = signal<string | null>(null);
  protected readonly searchTerm = signal('');
  protected readonly visibleContactIds = signal<ReadonlySet<string>>(new Set());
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
  protected readonly soonExpiringDocuments = computed(() => this.dueSoonDocuments());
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
  protected readonly nonCompliantCount = computed(
    () => this.nonCompliantDrivers().length + this.nonCompliantVehicles().length,
  );
  protected readonly restrictedCount = computed(
    () =>
      this.owners().filter((owner) => owner.status === 'SUSPENDED').length +
      this.drivers().filter((driver) => driver.status === 'SUSPENDED').length +
      this.vehicles().filter((vehicle) => vehicle.status === 'SUSPENDED').length,
  );
  protected readonly chartBars = computed<ComplianceChartBar[]>(() => {
    const values = [
      { label: 'Chauffeurs non conformes', value: this.nonCompliantDrivers().length, color: '#b84b45' },
      { label: 'Véhicules non conformes', value: this.nonCompliantVehicles().length, color: '#d88736' },
      { label: 'Documents expirés', value: this.expiredDocuments().length, color: '#8f4b9e' },
      { label: 'Bientôt expirés', value: this.soonExpiringDocuments().length, color: '#c69a2d' },
      { label: 'Profils restreints', value: this.restrictedCount(), color: '#64748b' },
    ];
    const maximum = Math.max(1, ...values.map((item) => item.value));
    return values.map((item) => ({
      ...item,
      percentage: item.value === 0 ? 0 : Math.max(5, (item.value / maximum) * 100),
    }));
  });
  protected readonly trackedCases = computed(() => {
    const cases: ComplianceCase[] = [];

    for (const driver of this.nonCompliantDrivers()) {
      cases.push({
        id: `driver-${driver.id}`,
        reference: driver.id,
        name: this.fullName(driver.first_name, driver.last_name),
        kind: 'Chauffeur',
        status: 'Non conforme',
        reason: this.complianceReasons(driver.compliance_reasons),
        phone: driver.phone,
      });
    }

    for (const vehicle of this.nonCompliantVehicles()) {
      const owner = this.owners().find((item) => item.id === vehicle.owner_id);
      cases.push({
        id: `vehicle-${vehicle.id}`,
        reference: vehicle.registration_number,
        name: vehicle.registration_number,
        kind: 'Véhicule',
        status: 'Non conforme',
        reason: this.complianceReasons(vehicle.compliance_reasons),
        phone: owner?.phone ?? '',
      });
    }

    for (const document of this.soonExpiringDocuments()) {
      const target = this.documentSubject(document);
      cases.push({
        id: `document-${document.id}`,
        reference: target.reference,
        name: target.name,
        kind: target.kind,
        status: 'À surveiller',
        reason: `${this.documentLabel(document.type)} · échéance ${document.expires_on}`,
        phone: target.phone,
      });
    }

    for (const owner of this.owners().filter((item) => item.status === 'SUSPENDED')) {
      cases.push({
        id: `owner-${owner.id}`,
        reference: owner.id,
        name: this.fullName(owner.first_name, owner.last_name),
        kind: 'Propriétaire',
        status: 'Restreint',
        reason: 'Profil suspendu par l’administration',
        phone: owner.phone,
      });
    }

    for (const driver of this.drivers().filter((item) => item.status === 'SUSPENDED')) {
      cases.push({
        id: `restricted-driver-${driver.id}`,
        reference: driver.id,
        name: this.fullName(driver.first_name, driver.last_name),
        kind: 'Chauffeur',
        status: 'Restreint',
        reason: 'Profil suspendu par l’administration',
        phone: driver.phone,
      });
    }

    for (const vehicle of this.vehicles().filter((item) => item.status === 'SUSPENDED')) {
      const owner = this.owners().find((item) => item.id === vehicle.owner_id);
      cases.push({
        id: `restricted-vehicle-${vehicle.id}`,
        reference: vehicle.registration_number,
        name: vehicle.registration_number,
        kind: 'Véhicule',
        status: 'Restreint',
        reason: 'Véhicule suspendu par l’administration',
        phone: owner?.phone ?? '',
      });
    }

    const query = this.searchTerm().trim().toLowerCase();
    return cases
      .filter(
        (item) =>
          !query ||
          `${item.name} ${item.reference} ${item.reason} ${item.status} ${item.kind}`
            .toLowerCase()
            .includes(query),
      )
      .sort((left, right) => {
        const order = { 'Non conforme': 0, 'Restreint': 1, 'À surveiller': 2 };
        return order[left.status] - order[right.status] || left.name.localeCompare(right.name);
      });
  });
  protected readonly recommendation = computed(() => {
    const expiredAuthorizations = this.expiredDocuments().filter(
      (document) =>
        document.type === 'OPERATING_AUTHORIZATION' || document.type === 'OPERATING_PERMIT',
    ).length;
    if (expiredAuthorizations) {
      return `Prioriser ${expiredAuthorizations} autorisation(s) d’exploitation expirée(s) et contacter les propriétaires concernés pour régularisation.`;
    }
    if (this.expiredDocuments().length) {
      return `Examiner les ${this.expiredDocuments().length} document(s) expiré(s) et accompagner les dossiers concernés vers leur régularisation.`;
    }
    if (this.soonExpiringDocuments().length) {
      return `Contacter les personnes concernées par les ${this.soonExpiringDocuments().length} document(s) bientôt expiré(s) afin d’anticiper leur renouvellement.`;
    }
    return 'Aucun document expiré ou bientôt expiré dans les données actuellement chargées.';
  });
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
      owners: this.api.owners(),
      drivers: this.api.drivers(),
      vehicles: this.api.vehicles(),
      documents: this.api.documents(),
    })
      .pipe(finalize(() => this.loading.set(false)))
      .subscribe({
        next: (result) => {
          this.owners.set(result.owners);
          this.drivers.set(result.drivers);
          this.vehicles.set(result.vehicles);
          this.documents.set(result.documents);
        },
        error: (error: unknown) => this.error.set(this.errorMessage(error)),
      });
  }

  protected setSearch(event: Event): void {
    if (event.target instanceof HTMLInputElement) {
      this.searchTerm.set(event.target.value);
    }
  }

  protected toggleContact(id: string): void {
    this.visibleContactIds.update((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  protected contactVisible(id: string): boolean {
    return this.visibleContactIds().has(id);
  }

  protected documentLabel(type: DocumentType): string {
    const labels: Partial<Record<DocumentType, string>> = {
      CAPACITY_CERTIFICATE: 'Certificat de capacité',
      OPERATING_AUTHORIZATION: 'Autorisation d’exploitation',
      OPERATING_PERMIT: 'Autorisation d’exploitation',
      INSURANCE: 'Assurance',
    };
    return labels[type] ?? type.replaceAll('_', ' ').toLowerCase();
  }

  protected complianceReasons(reasons: string[]): string {
    return reasons.length
      ? reasons.map((reason) => this.reasonLabel(reason)).join(' · ')
      : 'Motif détaillé non fourni par le registre.';
  }

  protected fullName(firstName: string, lastName: string): string {
    return `${firstName} ${lastName}`.trim();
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

  private documentSubject(document: RegistryDocument): Omit<ComplianceCase, 'id' | 'status' | 'reason'> {
    if (document.vehicle_id) {
      const vehicle = this.vehicles().find((item) => item.id === document.vehicle_id);
      const owner = vehicle
        ? this.owners().find((item) => item.id === vehicle.owner_id)
        : undefined;
      return {
        reference: vehicle?.registration_number ?? document.vehicle_id,
        name: vehicle?.registration_number ?? document.vehicle_id,
        kind: 'Véhicule',
        phone: owner?.phone ?? '',
      };
    }
    if (document.driver_id) {
      const driver = this.drivers().find((item) => item.id === document.driver_id);
      return {
        reference: driver ? this.fullName(driver.first_name, driver.last_name) : document.driver_id,
        name: driver ? this.fullName(driver.first_name, driver.last_name) : document.driver_id,
        kind: 'Chauffeur',
        phone: driver?.phone ?? '',
      };
    }
    const owner = this.owners().find((item) => item.id === document.owner_id);
    const name = owner
      ? this.fullName(owner.first_name, owner.last_name)
      : document.owner_id ?? 'Dossier';
    return {
      reference: name,
      name,
      kind: 'Propriétaire',
      phone: owner?.phone ?? '',
    };
  }

  private reasonLabel(reason: string): string {
    const labels: Record<string, string> = {
      CAPACITY_CERTIFICATE: 'Certificat de capacité manquant ou expiré',
      OPERATING_AUTHORIZATION: 'Autorisation d’exploitation manquante ou expirée',
      OPERATING_PERMIT: 'Autorisation d’exploitation manquante ou expirée',
      INSURANCE: 'Assurance manquante ou expirée',
    };
    return labels[reason] ?? reason.replaceAll('_', ' ').toLowerCase();
  }

  private today(): string {
    const now = new Date();
    const month = String(now.getMonth() + 1).padStart(2, '0');
    const day = String(now.getDate()).padStart(2, '0');
    return `${now.getFullYear()}-${month}-${day}`;
  }

  private dateAfter(days: number): string {
    const date = new Date();
    date.setDate(date.getDate() + days);
    const month = String(date.getMonth() + 1).padStart(2, '0');
    const day = String(date.getDate()).padStart(2, '0');
    return `${date.getFullYear()}-${month}-${day}`;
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
