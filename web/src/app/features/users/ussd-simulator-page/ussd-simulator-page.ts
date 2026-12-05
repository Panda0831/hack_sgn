import { Component, computed, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { finalize, forkJoin } from 'rxjs';
import {
  NotificationApiService,
  UssdSimulationResult,
} from '../../../core/admin/notification-api.service';
import { RegistryApiService } from '../../../core/admin/registry-api.service';
import {
  DocumentType,
  DriverProfile,
  OwnerProfile,
  RegistryDocument,
  Vehicle,
} from '../../../core/admin/registry-api.models';

interface EligibleDocument {
  document: RegistryDocument;
  recipientName: string;
  phone: string;
  recipientType: 'Propriétaire' | 'Chauffeur';
}

const DOCUMENT_LABELS: Record<DocumentType, string> = {
  IDENTITY_CARD: 'Pièce d’identité',
  PATENTE: 'Patente',
  PURPLE_CARD: 'Carte violette',
  INSPECTION: 'Visite technique',
  CONFORMITY: 'Certificat de conformité',
  INSURANCE: 'Assurance',
  REGISTRATION_CARD: 'Carte grise',
  VIGNETTE: 'Vignette',
  DRIVER_LICENSE: 'Permis de conduire',
  PROVISIONAL_LICENSE_1: 'Permis provisoire 1',
  PROVISIONAL_LICENSE_2: 'Permis provisoire 2',
  CAPACITY_CERTIFICATE: 'Certificat de capacité',
  OPERATING_AUTHORIZATION: 'Autorisation d’exploitation',
  OPERATING_PERMIT: 'Autorisation d’exploitation',
  OTHER: 'Autre document',
};

@Component({
  selector: 'app-ussd-simulator-page',
  imports: [RouterLink],
  templateUrl: './ussd-simulator-page.html',
  styleUrl: './ussd-simulator-page.css',
})
export class UssdSimulatorPage {
  private readonly registryApi = inject(RegistryApiService);
  private readonly notificationApi = inject(NotificationApiService);

  protected readonly loading = signal(true);
  protected readonly submitting = signal(false);
  protected readonly error = signal<string | null>(null);
  protected readonly owners = signal<OwnerProfile[]>([]);
  protected readonly drivers = signal<DriverProfile[]>([]);
  protected readonly vehicles = signal<Vehicle[]>([]);
  protected readonly documents = signal<RegistryDocument[]>([]);
  protected readonly selectedDocumentId = signal('');
  protected readonly selectedDays = signal(7);
  protected readonly result = signal<UssdSimulationResult | null>(null);

  protected readonly eligibleDocuments = computed(() => {
    const ownersById = new Map(this.owners().map((owner) => [owner.id, owner]));
    const driversById = new Map(this.drivers().map((driver) => [driver.id, driver]));
    const vehiclesById = new Map(this.vehicles().map((vehicle) => [vehicle.id, vehicle]));
    const candidates: EligibleDocument[] = [];

    for (const document of this.documents()) {
      if (document.status !== 'ACTIVE') continue;
      if (document.owner_id) {
        const owner = ownersById.get(document.owner_id);
        if (owner?.user_id) candidates.push(this.eligible(document, owner, 'Propriétaire'));
      } else if (document.vehicle_id) {
        const vehicle = vehiclesById.get(document.vehicle_id);
        const owner = vehicle ? ownersById.get(vehicle.owner_id) : undefined;
        if (owner?.user_id) candidates.push(this.eligible(document, owner, 'Propriétaire'));
      } else if (document.driver_id) {
        const driver = driversById.get(document.driver_id);
        if (driver?.user_id) candidates.push(this.eligible(document, driver, 'Chauffeur'));
      }
    }
    return candidates.sort((left, right) =>
      left.document.expires_on.localeCompare(right.document.expires_on),
    );
  });

  protected readonly selected = computed(
    () =>
      this.eligibleDocuments().find((item) => item.document.id === this.selectedDocumentId()) ??
      null,
  );

  constructor() {
    this.load();
  }

  protected load(): void {
    this.loading.set(true);
    this.error.set(null);
    forkJoin({
      owners: this.registryApi.owners(),
      drivers: this.registryApi.drivers(),
      vehicles: this.registryApi.vehicles(),
      documents: this.registryApi.documents(),
    })
      .pipe(finalize(() => this.loading.set(false)))
      .subscribe({
        next: (data) => {
          this.owners.set(data.owners);
          this.drivers.set(data.drivers);
          this.vehicles.set(data.vehicles);
          this.documents.set(data.documents);
          const first = this.eligibleDocuments()[0];
          if (!this.selectedDocumentId() && first) this.selectedDocumentId.set(first.document.id);
        },
        error: () => this.error.set('Impossible de charger les profils et documents du registre.'),
      });
  }

  protected setDocument(event: Event): void {
    this.selectedDocumentId.set((event.target as HTMLSelectElement).value);
    this.result.set(null);
  }

  protected setDays(event: Event): void {
    this.selectedDays.set(Number((event.target as HTMLSelectElement).value));
    this.result.set(null);
  }

  protected simulate(): void {
    const selected = this.selected();
    if (!selected || this.submitting()) return;
    this.submitting.set(true);
    this.error.set(null);
    this.result.set(null);
    this.notificationApi
      .simulateUssdExpiry(selected.document.id, this.selectedDays())
      .pipe(finalize(() => this.submitting.set(false)))
      .subscribe({
        next: (result) => {
          this.result.set(result);
          this.notificationApi.refreshUnreadCount();
        },
        error: (error: unknown) =>
          this.error.set(
            error instanceof Error && 'error' in error
              ? ((error as { error?: { detail?: string } }).error?.detail ??
                  'La simulation a échoué.')
              : 'La simulation a échoué.',
          ),
      });
  }

  protected documentLabel(type: DocumentType): string {
    return DOCUMENT_LABELS[type] ?? type;
  }

  protected date(value: string): string {
    return new Intl.DateTimeFormat('fr-FR', { dateStyle: 'long' }).format(
      new Date(`${value}T12:00:00`),
    );
  }

  private eligible(
    document: RegistryDocument,
    profile: OwnerProfile | DriverProfile,
    recipientType: EligibleDocument['recipientType'],
  ): EligibleDocument {
    return {
      document,
      recipientName: `${profile.first_name} ${profile.last_name}`.trim() || recipientType,
      phone: profile.phone,
      recipientType,
    };
  }
}
