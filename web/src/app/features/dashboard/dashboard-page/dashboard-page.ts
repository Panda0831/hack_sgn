import { HttpErrorResponse } from '@angular/common/http';
import { Component, inject, signal } from '@angular/core';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { finalize, forkJoin, of } from 'rxjs';
import { RegistryApiService } from '../../../core/admin/registry-api.service';
import { IssuedDocument } from '../../../core/admin/registry-api.models';
import { AuthSessionService } from '../../../core/auth/auth-session.service';
import { AnalyticsApiService } from '../../../core/analytics/analytics-api.service';
import {
  AnalyticsAnomaly,
  AnalyticsDrivers,
  AnalyticsOverview,
  AnalyticsPeriod,
  AnalyticsTraffic,
  PaginatedAnalyticsAnomalies,
} from '../../../core/analytics/analytics.models';

const DEFAULT_TO = new Date();
const DEFAULT_FROM = new Date(DEFAULT_TO);
DEFAULT_FROM.setDate(DEFAULT_FROM.getDate() - 30);
const toDateInput = (date: Date): string => date.toISOString().slice(0, 10);

interface RegistrySummary {
  owners: number;
  drivers: number;
  vehicles: number;
  tukTuks: number;
  cycloPousses: number;
  pending: number;
  validDocuments: number;
  expiredDocuments: number;
  inspections: number;
  issuedDocuments: number | null;
}

interface PeriodComparison {
  previousPeriod: AnalyticsPeriod;
  activeVehicles: number;
  compliantVehicles: number;
  trafficObservations: number;
}

interface TrendValue {
  label: string;
  direction: 'up' | 'down' | 'same' | 'new';
}

function dateInputValue(date: Date): string {
  return date.toISOString().slice(0, 10);
}

function precedingPeriod(period: AnalyticsPeriod): AnalyticsPeriod {
  const start = new Date(`${period.from}T00:00:00Z`);
  const end = new Date(`${period.to}T00:00:00Z`);
  const periodDays = Math.round((end.getTime() - start.getTime()) / 86_400_000) + 1;
  const previousEnd = new Date(start.getTime() - 86_400_000);
  const previousStart = new Date(previousEnd.getTime() - (periodDays - 1) * 86_400_000);
  return { from: dateInputValue(previousStart), to: dateInputValue(previousEnd) };
}

@Component({
  selector: 'app-dashboard-page',
  imports: [ReactiveFormsModule, RouterLink],
  templateUrl: './dashboard-page.html',
})
export class DashboardPage {
  private readonly api = inject(AnalyticsApiService);
  private readonly registryApi = inject(RegistryApiService);
  private readonly session = inject(AuthSessionService);
  private overviewRequestId = 0;
  private driversRequestId = 0;
  private anomaliesRequestId = 0;
  private trafficRequestId = 0;
  private comparisonRequestId = 0;

  protected readonly periodForm = new FormGroup({
    from: new FormControl(toDateInput(DEFAULT_FROM), {
      nonNullable: true,
      validators: [Validators.required],
    }),
    to: new FormControl(toDateInput(DEFAULT_TO), {
      nonNullable: true,
      validators: [Validators.required],
    }),
    zone: new FormControl('', { nonNullable: true }),
  });
  protected readonly periodError = signal<string | null>(null);
  protected readonly activePeriod = signal<AnalyticsPeriod | null>(null);
  protected readonly overview = signal<AnalyticsOverview | null>(null);
  protected readonly drivers = signal<AnalyticsDrivers | null>(null);
  protected readonly anomalies = signal<PaginatedAnalyticsAnomalies | null>(null);
  protected readonly traffic = signal<AnalyticsTraffic | null>(null);
  protected readonly registrySummary = signal<RegistrySummary | null>(null);
  protected readonly comparison = signal<PeriodComparison | null>(null);
  protected readonly comparisonLoading = signal(false);
  protected readonly comparisonError = signal<string | null>(null);
  protected readonly overviewLoading = signal(false);
  protected readonly driversLoading = signal(false);
  protected readonly anomaliesLoading = signal(false);
  protected readonly trafficLoading = signal(false);
  protected readonly registryLoading = signal(false);
  protected readonly overviewError = signal<string | null>(null);
  protected readonly driversError = signal<string | null>(null);
  protected readonly anomaliesError = signal<string | null>(null);
  protected readonly trafficError = signal<string | null>(null);
  protected readonly registryError = signal<string | null>(null);
  protected readonly activeZone = signal('');

  constructor() {
    this.loadPeriod();
    this.loadRegistrySummary();
  }

  protected loadPeriod(): void {
    this.periodForm.markAllAsTouched();
    const { from, to, zone } = this.periodForm.getRawValue();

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
    this.activeZone.set(zone.trim());
    this.comparison.set(null);
    this.loadOverview(period);
    this.loadDrivers(period);
    this.loadAnomalies(period);
    this.loadTraffic(period);
    this.loadComparison(period);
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

  protected trendBarScale(value: number, comparisonValue: number): number {
    const maximum = Math.max(value, comparisonValue);
    return maximum === 0 ? 0 : value / maximum;
  }

  protected complianceBarScale(compliant: number, total: number): number {
    return total === 0 ? 0 : compliant / total;
  }

  protected countTrend(current: number, previous: number): TrendValue {
    const difference = current - previous;
    if (difference === 0) return { label: 'Stable', direction: 'same' };
    if (previous === 0) {
      return {
        label: `${difference > 0 ? '+' : '−'}${this.formatNumber(Math.abs(difference))} · démarrage`,
        direction: 'new',
      };
    }
    const change = Math.round((Math.abs(difference) / previous) * 100);
    return {
      label: `${difference > 0 ? '+' : '−'}${this.formatNumber(Math.abs(difference))} · ${change}%`,
      direction: difference > 0 ? 'up' : 'down',
    };
  }

  protected rateTrend(
    currentCompliant: number,
    currentTotal: number,
    previousCompliant: number,
    previousTotal: number,
  ): TrendValue {
    const currentRate = currentTotal === 0 ? 0 : currentCompliant / currentTotal;
    const previousRate = previousTotal === 0 ? 0 : previousCompliant / previousTotal;
    const difference = Math.round((currentRate - previousRate) * 100);
    if (difference === 0) return { label: 'Stable', direction: 'same' };
    return {
      label: `${difference > 0 ? '+' : '−'}${Math.abs(difference)} point${Math.abs(difference) > 1 ? 's' : ''}`,
      direction: difference > 0 ? 'up' : 'down',
    };
  }

  protected complianceRate(current: number, total: number): number {
    return this.percentage(current, total);
  }

  protected trendDirection(trend: TrendValue): string {
    return `trend-value--${trend.direction}`;
  }

  protected retryPeriod(): void {
    const period = this.activePeriod();
    if (!period) return;
    this.loadOverview(period);
    this.loadDrivers(period);
    this.loadAnomalies(period);
    this.loadTraffic(period);
    this.loadComparison(period);
  }

  private loadComparison(period: AnalyticsPeriod): void {
    const requestId = ++this.comparisonRequestId;
    const previousPeriod = precedingPeriod(period);
    this.comparisonLoading.set(true);
    this.comparisonError.set(null);
    forkJoin({
      overview: this.api.getOverview(previousPeriod, this.activeZone()),
      traffic: this.api.getTraffic(previousPeriod, this.activeZone()),
    })
      .pipe(finalize(() => {
        if (requestId === this.comparisonRequestId) this.comparisonLoading.set(false);
      }))
      .subscribe({
        next: ({ overview, traffic }) => {
          if (requestId !== this.comparisonRequestId) return;
          this.comparison.set({
            previousPeriod,
            activeVehicles: overview.active_vehicles,
            compliantVehicles: overview.compliant,
            trafficObservations: traffic.observations,
          });
        },
        error: (error: unknown) => {
          if (requestId === this.comparisonRequestId) {
            this.comparisonError.set(
              this.errorMessage(error, 'Impossible de comparer les périodes.'),
            );
          }
        },
      });
  }

  private loadOverview(period: AnalyticsPeriod): void {
    const requestId = ++this.overviewRequestId;
    this.overviewLoading.set(true);
    this.overviewError.set(null);
    this.api
      .getOverview(period, this.activeZone())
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
      .getTraffic(period, this.activeZone())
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

  protected loadRegistrySummary(): void {
    const canReadIssuedDocuments = this.session.account?.role === 'MUNICIPAL_AGENT';
    this.registryLoading.set(true);
    this.registryError.set(null);
    forkJoin({
      owners: this.registryApi.owners(),
      drivers: this.registryApi.drivers(),
      vehicles: this.registryApi.vehicles(),
      documents: this.registryApi.documents(),
      inspections: this.registryApi.inspections(1),
      issuedDocuments: canReadIssuedDocuments ? this.registryApi.issuedDocuments() : of(null),
    })
      .pipe(finalize(() => this.registryLoading.set(false)))
      .subscribe({
        next: (data) => {
          const today = toDateInput(new Date());
          this.registrySummary.set({
            owners: data.owners.length,
            drivers: data.drivers.length,
            vehicles: data.vehicles.length,
            tukTuks: data.vehicles.filter((vehicle) => vehicle.type === 'TUK_TUK').length,
            cycloPousses: data.vehicles.filter((vehicle) => vehicle.type === 'CYCLO_POUSSE').length,
            pending: [...data.owners, ...data.drivers, ...data.vehicles, ...data.documents].filter(
              (item) => item.status === 'PENDING',
            ).length,
            validDocuments: data.documents.filter(
              (document) => document.status === 'ACTIVE' && document.expires_on >= today,
            ).length,
            expiredDocuments: data.documents.filter(
              (document) => document.status === 'ACTIVE' && document.expires_on < today,
            ).length,
            inspections: data.inspections.count,
            issuedDocuments:
              data.issuedDocuments?.filter((document) => document.status === 'ISSUED').length ??
              null,
          });
        },
        error: (error: unknown) =>
          this.registryError.set(
            this.errorMessage(error, 'Impossible de charger les totaux du registre.'),
          ),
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
