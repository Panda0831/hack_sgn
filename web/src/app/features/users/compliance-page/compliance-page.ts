import { HttpErrorResponse } from '@angular/common/http';
import { Component, computed, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { finalize, forkJoin } from 'rxjs';
import {
  DocumentType,
  DriverProfile,
  OwnerProfile,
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

@Component({
  selector: 'app-compliance-page',
  imports: [RouterLink],
  templateUrl: './compliance-page.html',
  styleUrls: ['./compliance-page.css', './compliance-dashboard.css'],
})
export class CompliancePage {
  private readonly api = inject(RegistryApiService);

  protected readonly owners = signal<OwnerProfile[]>([]);
  protected readonly drivers = signal<DriverProfile[]>([]);
  protected readonly vehicles = signal<Vehicle[]>([]);
  protected readonly documents = signal<RegistryDocument[]>([]);
  protected readonly loading = signal(true);
  protected readonly error = signal<string | null>(null);
  protected readonly searchTerm = signal('');
  protected readonly visibleContactIds = signal<ReadonlySet<string>>(new Set());
  protected readonly expiredDocuments = computed(() => {
    const today = this.today();
    return this.documents().filter(
      (document) => document.status === 'ACTIVE' && document.expires_on < today,
    );
  });
  protected readonly soonExpiringDocuments = computed(() => {
    const today = this.today();
    const limit = this.dateAfter(30);
    return this.documents().filter(
      (document) =>
        document.status === 'ACTIVE' &&
        document.expires_on >= today &&
        document.expires_on <= limit,
    );
  });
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

  constructor() {
    this.load();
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

  protected vehicleLabel(vehicleId: string | null): string {
    if (!vehicleId) return '—';
    const vehicle = this.vehicles().find((item) => item.id === vehicleId);
    return vehicle?.registration_number ?? vehicleId;
  }

  protected driverLabel(driverId: string | null): string {
    if (!driverId) return '—';
    const driver = this.drivers().find((item) => item.id === driverId);
    return driver ? this.fullName(driver.first_name, driver.last_name) : driverId;
  }

  protected documentTarget(document: RegistryDocument): string {
    if (document.vehicle_id) return this.vehicleLabel(document.vehicle_id);
    if (document.driver_id) return this.driverLabel(document.driver_id);
    return document.owner_id ?? '—';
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

  private errorMessage(error: unknown): string {
    if (!(error instanceof HttpErrorResponse)) {
      return 'Impossible de charger les données de conformité.';
    }
    if (error.status === 401) return 'Votre session a expiré. Reconnectez-vous pour continuer.';
    if (error.status === 403) return 'Votre compte ne peut pas consulter ces données.';
    return 'Impossible de charger les données de conformité.';
  }
}
