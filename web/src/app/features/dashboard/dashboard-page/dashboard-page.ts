import { HttpErrorResponse } from '@angular/common/http';
import { Component, inject, signal } from '@angular/core';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { finalize } from 'rxjs';
import { AnalyticsApiService } from '../../../core/analytics/analytics-api.service';
import {
  AnalyticsAnomaly,
  AnalyticsDrivers,
  AnalyticsOverview,
  AnalyticsPeriod,
  AnalyticsTraffic,
  PaginatedAnalyticsAnomalies,
} from '../../../core/analytics/analytics.models';

@Component({
  selector: 'app-dashboard-page',
  imports: [ReactiveFormsModule, RouterLink],
  templateUrl: './dashboard-page.html',
})
export class DashboardPage {
  private readonly api = inject(AnalyticsApiService);
  private overviewRequestId = 0;
  private driversRequestId = 0;
  private anomaliesRequestId = 0;
  private trafficRequestId = 0;

  protected readonly periodForm = new FormGroup({
    from: new FormControl('2026-12-01', {
      nonNullable: true,
      validators: [Validators.required],
    }),
    to: new FormControl('2026-12-04', {
      nonNullable: true,
      validators: [Validators.required],
    }),
  });
  protected readonly periodError = signal<string | null>(null);
  protected readonly activePeriod = signal<AnalyticsPeriod | null>(null);
  protected readonly overview = signal<AnalyticsOverview | null>(null);
  protected readonly drivers = signal<AnalyticsDrivers | null>(null);
  protected readonly anomalies = signal<PaginatedAnalyticsAnomalies | null>(null);
  protected readonly traffic = signal<AnalyticsTraffic | null>(null);
  protected readonly overviewLoading = signal(false);
  protected readonly driversLoading = signal(false);
  protected readonly anomaliesLoading = signal(false);
  protected readonly trafficLoading = signal(false);
  protected readonly overviewError = signal<string | null>(null);
  protected readonly driversError = signal<string | null>(null);
  protected readonly anomaliesError = signal<string | null>(null);
  protected readonly trafficError = signal<string | null>(null);

  constructor() {
    this.loadPeriod();
  }

  protected loadPeriod(): void {
    this.periodForm.markAllAsTouched();
    const { from, to } = this.periodForm.getRawValue();

    if (this.periodForm.invalid || from > to) {
      this.periodError.set(
        from > to
          ? 'La date de fin doit être postérieure ou égale à la date de début.'
          : 'Choisissez une date de début et une date de fin.',
      );
      return;
    }

    this.periodError.set(null);
    const period = { from, to };
    this.activePeriod.set(period);
    this.loadOverview(period);
    this.loadDrivers(period);
    this.loadAnomalies(period);
    this.loadTraffic(period);
  }

  protected anomalyLabel(anomaly: AnalyticsAnomaly): string {
    const labels: Record<string, string> = {
      DUPLICATE_REGISTRATION: 'Immatriculation en double',
      DUPLICATE_DOCUMENT: 'Document en double',
      OVERLAPPING_ASSIGNMENT: 'Affectations qui se chevauchent',
      OVERLAPPING_SHIFT: 'Relèves qui se chevauchent',
    };
    return labels[anomaly.type] ?? anomaly.type.replaceAll('_', ' ').toLowerCase();
  }

  protected formatNumber(value: number): string {
    return new Intl.NumberFormat('fr-FR').format(value);
  }

  protected percentage(value: number, total: number): number {
    return total === 0 ? 0 : Math.round((value / total) * 100);
  }

  protected retryPeriod(): void {
    const period = this.activePeriod();
    if (!period) return;
    this.loadOverview(period);
    this.loadDrivers(period);
    this.loadAnomalies(period);
    this.loadTraffic(period);
  }

  private loadOverview(period: AnalyticsPeriod): void {
    const requestId = ++this.overviewRequestId;
    this.overviewLoading.set(true);
    this.overviewError.set(null);
    this.api
      .getOverview(period)
      .pipe(
        finalize(() => {
          if (requestId === this.overviewRequestId) this.overviewLoading.set(false);
        }),
      )
      .subscribe({
        next: (result) => {
          if (requestId === this.overviewRequestId) this.overview.set(result);
        },
        error: (error: unknown) => {
          if (requestId === this.overviewRequestId) {
            this.overviewError.set(
              this.errorMessage(error, 'Impossible de charger les indicateurs du parc.'),
            );
          }
        },
      });
  }

  private loadDrivers(period: AnalyticsPeriod): void {
    const requestId = ++this.driversRequestId;
    this.driversLoading.set(true);
    this.driversError.set(null);
    this.api
      .getDrivers(period)
      .pipe(finalize(() => {
        if (requestId === this.driversRequestId) this.driversLoading.set(false);
      }))
      .subscribe({
        next: (result) => {
          if (requestId === this.driversRequestId) this.drivers.set(result);
        },
        error: (error: unknown) => {
          if (requestId === this.driversRequestId) {
            this.driversError.set(
              this.errorMessage(error, 'Impossible de charger les statistiques conducteurs.'),
            );
          }
        },
      });
  }

  private loadAnomalies(period: AnalyticsPeriod): void {
    const requestId = ++this.anomaliesRequestId;
    this.anomaliesLoading.set(true);
    this.anomaliesError.set(null);
    this.api
      .getAnomalies(period)
      .pipe(
        finalize(() => {
          if (requestId === this.anomaliesRequestId) this.anomaliesLoading.set(false);
        }),
      )
      .subscribe({
        next: (result) => {
          if (requestId === this.anomaliesRequestId) this.anomalies.set(result);
        },
        error: (error: unknown) => {
          if (requestId === this.anomaliesRequestId) {
            this.anomaliesError.set(
              this.errorMessage(error, 'Impossible de charger les anomalies.'),
            );
          }
        },
      });
  }

  private loadTraffic(period: AnalyticsPeriod): void {
    const requestId = ++this.trafficRequestId;
    this.trafficLoading.set(true);
    this.trafficError.set(null);
    this.api
      .getTraffic(period)
      .pipe(
        finalize(() => {
          if (requestId === this.trafficRequestId) this.trafficLoading.set(false);
        }),
      )
      .subscribe({
        next: (result) => {
          if (requestId === this.trafficRequestId) this.traffic.set(result);
        },
        error: (error: unknown) => {
          if (requestId === this.trafficRequestId) {
            this.trafficError.set(
              this.errorMessage(error, 'Impossible de charger les comptages de trafic.'),
            );
          }
        },
      });
  }

  private errorMessage(error: unknown, fallback: string): string {
    if (!(error instanceof HttpErrorResponse)) return fallback;
    if (error.status === 401) return 'Votre session a expiré. Reconnectez-vous pour continuer.';
    if (error.status === 403) return 'Votre compte ne peut pas consulter ces données.';

    const body: unknown = error.error;
    if (typeof body !== 'object' || body === null) return fallback;
    const message = (body as Record<string, unknown>)['message'];
    return typeof message === 'string' ? message : fallback;
  }
}
