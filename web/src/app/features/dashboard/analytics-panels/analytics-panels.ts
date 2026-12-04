import { HttpErrorResponse } from '@angular/common/http';
import { Component, inject, signal } from '@angular/core';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { finalize } from 'rxjs';
import { AnalyticsApiService } from '../../../core/analytics/analytics-api.service';
import {
  AnalyticsHeatmap,
  AnalyticsHeatmapFeature,
  AnalyticsHeatmapSource,
  AnalyticsOverview,
  AnalyticsPeriod,
  AnalyticsQuotaSimulation,
  AnalyticsTraffic,
} from '../../../core/analytics/analytics.models';

@Component({
  selector: 'app-analytics-panels',
  imports: [ReactiveFormsModule],
  templateUrl: './analytics-panels.html',
  styleUrl: './analytics-panels.css',
})
export class AnalyticsPanels {
  private readonly api = inject(AnalyticsApiService);
  private overviewRequestId = 0;
  private trafficRequestId = 0;
  private heatmapRequestId = 0;
  private simulationRequestId = 0;

  protected readonly filterForm = new FormGroup({
    from: new FormControl('2026-12-01', {
      nonNullable: true,
      validators: [Validators.required],
    }),
    to: new FormControl('2026-12-04', {
      nonNullable: true,
      validators: [Validators.required],
    }),
    zone: new FormControl('', { nonNullable: true }),
    source: new FormControl<AnalyticsHeatmapSource>('traffic_counts', {
      nonNullable: true,
    }),
  });
  protected readonly quotaForm = new FormGroup({
    proposedQuota: new FormControl(15, {
      nonNullable: true,
      validators: [Validators.required, Validators.min(0)],
    }),
  });

  protected readonly periodError = signal<string | null>(null);
  protected readonly quotaError = signal<string | null>(null);
  protected readonly overview = signal<AnalyticsOverview | null>(null);
  protected readonly traffic = signal<AnalyticsTraffic | null>(null);
  protected readonly heatmap = signal<AnalyticsHeatmap | null>(null);
  protected readonly simulation = signal<AnalyticsQuotaSimulation | null>(null);
  protected readonly overviewLoading = signal(false);
  protected readonly trafficLoading = signal(false);
  protected readonly heatmapLoading = signal(false);
  protected readonly simulationLoading = signal(false);
  protected readonly overviewError = signal<string | null>(null);
  protected readonly trafficError = signal<string | null>(null);
  protected readonly heatmapError = signal<string | null>(null);
  protected readonly simulationError = signal<string | null>(null);

  constructor() {
    this.loadAnalytics();
  }

  protected loadAnalytics(): void {
    this.filterForm.markAllAsTouched();
    const { from, to, zone, source } = this.filterForm.getRawValue();
    if (this.filterForm.invalid || from > to) {
      this.periodError.set(
        from > to
          ? 'La date de fin doit être postérieure ou égale à la date de début.'
          : 'Choisissez une date de début et une date de fin.',
      );
      return;
    }

    this.periodError.set(null);
    const period = { from, to };
    const normalizedZone = zone.trim() || undefined;
    this.loadOverview(period, normalizedZone);
    this.loadTraffic(period, normalizedZone);
    this.loadHeatmap(period, source);
  }

  protected simulateQuota(): void {
    this.quotaForm.markAllAsTouched();
    const proposedQuota = this.quotaForm.controls.proposedQuota.value;
    if (this.quotaForm.invalid || !Number.isInteger(proposedQuota)) {
      this.quotaError.set('Saisissez un quota entier positif ou nul.');
      return;
    }

    const requestId = ++this.simulationRequestId;
    this.simulationLoading.set(true);
    this.simulationError.set(null);
    this.api
      .simulateQuota(proposedQuota)
      .pipe(
        finalize(() => {
          if (requestId === this.simulationRequestId) this.simulationLoading.set(false);
        }),
      )
      .subscribe({
        next: (result) => {
          if (requestId === this.simulationRequestId) this.simulation.set(result);
        },
        error: (error: unknown) => {
          if (requestId === this.simulationRequestId) {
            this.simulationError.set(
              this.errorMessage(error, 'Impossible de calculer ce scénario de quota.'),
            );
          }
        },
      });
    this.quotaError.set(null);
  }

  protected points(): AnalyticsHeatmapFeature[] {
    return this.heatmap()?.features.features ?? [];
  }

  protected formatNumber(value: number): string {
    return new Intl.NumberFormat('fr-FR').format(value);
  }

  protected formatCoordinate(value: number): string {
    return value.toFixed(4);
  }

  private loadOverview(period: AnalyticsPeriod, zone?: string): void {
    const requestId = ++this.overviewRequestId;
    this.overviewLoading.set(true);
    this.overviewError.set(null);
    this.api
      .getOverview(period, zone)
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

  private loadTraffic(period: AnalyticsPeriod, zone?: string): void {
    const requestId = ++this.trafficRequestId;
    this.trafficLoading.set(true);
    this.trafficError.set(null);
    this.api
      .getTraffic(period, zone)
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

  private loadHeatmap(period: AnalyticsPeriod, source: AnalyticsHeatmapSource): void {
    const requestId = ++this.heatmapRequestId;
    this.heatmapLoading.set(true);
    this.heatmapError.set(null);
    this.api
      .getHeatmap(period, source)
      .pipe(
        finalize(() => {
          if (requestId === this.heatmapRequestId) this.heatmapLoading.set(false);
        }),
      )
      .subscribe({
        next: (result) => {
          if (requestId === this.heatmapRequestId) this.heatmap.set(result);
        },
        error: (error: unknown) => {
          if (requestId === this.heatmapRequestId) {
            this.heatmapError.set(
              this.errorMessage(error, 'Impossible de charger les points de heatmap.'),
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
