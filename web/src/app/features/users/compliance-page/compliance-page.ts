import { HttpErrorResponse } from '@angular/common/http';
import { Component, computed, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { finalize, forkJoin } from 'rxjs';
import {
  DriverProfile,
  RegistryDocument,
  Vehicle,
} from '../../../core/admin/registry-api.models';
import { RegistryApiService } from '../../../core/admin/registry-api.service';

@Component({
  selector: 'app-compliance-page',
  imports: [RouterLink],
  templateUrl: './compliance-page.html',
  styleUrl: './compliance-page.css',
})
export class CompliancePage {
  private readonly api = inject(RegistryApiService);

  protected readonly drivers = signal<DriverProfile[]>([]);
  protected readonly vehicles = signal<Vehicle[]>([]);
  protected readonly documents = signal<RegistryDocument[]>([]);
  protected readonly loading = signal(true);
  protected readonly error = signal<string | null>(null);
  protected readonly expiredDocuments = computed(() => {
    const today = this.today();
    return this.documents().filter(
      (document) => document.status === 'ACTIVE' && document.expires_on < today,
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

  constructor() {
    this.load();
  }

  protected load(): void {
    this.loading.set(true);
    this.error.set(null);
    forkJoin({
      drivers: this.api.drivers(),
      vehicles: this.api.vehicles(),
      documents: this.api.documents(),
    })
      .pipe(finalize(() => this.loading.set(false)))
      .subscribe({
        next: (result) => {
          this.drivers.set(result.drivers);
          this.vehicles.set(result.vehicles);
          this.documents.set(result.documents);
        },
        error: (error: unknown) => this.error.set(this.errorMessage(error)),
      });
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

  private today(): string {
    const now = new Date();
    const month = String(now.getMonth() + 1).padStart(2, '0');
    const day = String(now.getDate()).padStart(2, '0');
    return `${now.getFullYear()}-${month}-${day}`;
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
