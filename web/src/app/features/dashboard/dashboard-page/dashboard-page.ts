import { DatePipe } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { finalize, forkJoin, of } from 'rxjs';
import { AiApiService } from '../../../core/admin/ai-api.service';
import { DocumentType } from '../../../core/admin/registry-api.models';
import { RegistryApiService } from '../../../core/admin/registry-api.service';
import { AuthSessionService } from '../../../core/auth/auth-session.service';
import { AnalyticsApiService } from '../../../core/analytics/analytics-api.service';
import {
  AnalyticsAnomaly,
  AnalyticsDrivers,
  AnalyticsOverview,
  AnalyticsPeriod,
  DashboardTrends,
  MobilityPulse,
  AnalyticsTraffic,
  PaginatedAnalyticsAnomalies,
} from '../../../core/analytics/analytics.models';

const DEFAULT_TO = new Date();
const DEFAULT_FROM = new Date(DEFAULT_TO);
DEFAULT_FROM.setMonth(DEFAULT_FROM.getMonth() - 5);
const toDateInput = (date: Date): string =>
  `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`;

interface ExpiredDocumentCategory {
  type: DocumentType;
  label: string;
  count: number;
}

interface RegistrySummary {
  owners: number;
  drivers: number;
  vehicles: number;
  tukTuks: number;
  cycloPousses: number;
  nonCompliant: number;
  pending: number;
  openReports: number;
  validDocuments: number;
  expiredDocuments: number;
  inspections: number;
  issuedDocuments: number | null;
  expiredDocumentTypes: ExpiredDocumentCategory[];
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
  imports: [DatePipe, ReactiveFormsModule, RouterLink],
  templateUrl: './dashboard-page.html',
  styleUrl: './dashboard-overview.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DashboardPage {
  private readonly api = inject(AnalyticsApiService);
  private readonly registryApi = inject(RegistryApiService);
  private readonly aiApi = inject(AiApiService);
  private readonly session = inject(AuthSessionService);
  private overviewRequestId = 0;
  private driversRequestId = 0;
  private trendsRequestId = 0;
  private anomaliesRequestId = 0;
  private pulseRequestId = 0;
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
  protected readonly activeZone = signal('');
  protected readonly overview = signal<AnalyticsOverview | null>(null);
  protected readonly drivers = signal<AnalyticsDrivers | null>(null);
  protected readonly trends = signal<DashboardTrends | null>(null);
  protected readonly anomalies = signal<PaginatedAnalyticsAnomalies | null>(null);
  protected readonly pulse = signal<MobilityPulse | null>(null);
  protected readonly traffic = signal<AnalyticsTraffic | null>(null);
  protected readonly registrySummary = signal<RegistrySummary | null>(null);
  protected readonly comparison = signal<PeriodComparison | null>(null);
  protected readonly comparisonLoading = signal(false);
  protected readonly comparisonError = signal<string | null>(null);
  protected readonly overviewLoading = signal(false);
  protected readonly driversLoading = signal(false);
  protected readonly trendsLoading = signal(false);
  protected readonly anomaliesLoading = signal(false);
  protected readonly pulseLoading = signal(false);
  protected readonly trafficLoading = signal(false);
  protected readonly registryLoading = signal(false);
  protected readonly overviewError = signal<string | null>(null);
  protected readonly driversError = signal<string | null>(null);
  protected readonly trendsError = signal<string | null>(null);
  protected readonly anomaliesError = signal<string | null>(null);
  protected readonly pulseError = signal<string | null>(null);
  protected readonly trafficError = signal<string | null>(null);
  protected readonly registryError = signal<string | null>(null);
  protected readonly assistantAnswer = signal<string | null>(null);
  protected readonly assistantLoading = signal(false);
  protected readonly assistantError = signal<string | null>(null);
  protected readonly dashboardSummary = computed(() => {
    const data = this.registrySummary();
    if (!data) return 'Les indicateurs de synthèse apparaîtront après le chargement du registre.';
    const topCategory = data.expiredDocumentTypes[0];
    if (topCategory) {
      return `Le parc enregistré compte ${this.formatNumber(data.vehicles)} véhicules. Les ${topCategory.label.toLowerCase()} constituent la principale catégorie de documents expirés (${this.formatNumber(topCategory.count)}). Une campagne de régularisation est recommandée.`;
    }
    return `Le parc enregistré compte ${this.formatNumber(data.vehicles)} véhicules et ${this.formatNumber(data.pending)} dossiers en attente. Aucun document actif expiré n’a été recensé.`;
  });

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
    this.loadDashboardTrends(period);
    this.loadAnomalies(period);
    this.loadMobilityPulse(period);
    this.loadTraffic(period);
    this.loadComparison(period);
  }

  protected retryPeriod(): void {
    const period = this.activePeriod();
    if (!period) return;
    this.loadOverview(period);
    this.loadDrivers(period);
    this.loadDashboardTrends(period);
    this.loadAnomalies(period);
    this.loadMobilityPulse(period);
    this.loadTraffic(period);
    this.loadComparison(period);
  }

  protected loadRegistrySummary(): void {
    const canReadIssuedDocuments = this.session.account?.role === 'MUNICIPAL_AGENT';
    this.registryLoading.set(true);
    this.registryError.set(null);
    this.assistantAnswer.set(null);
    forkJoin({
      owners: this.registryApi.owners(),
      drivers: this.registryApi.drivers(),
      vehicles: this.registryApi.vehicles(),
      documents: this.registryApi.documents(),
      inspections: this.registryApi.inspections(1),
      issuedDocuments: canReadIssuedDocuments ? this.registryApi.issuedDocuments() : of(null),
      reports: this.registryApi.authorityReports(),
    })
      .pipe(finalize(() => this.registryLoading.set(false)))
      .subscribe({
        next: (data) => {
          const today = toDateInput(new Date());
          const expired = data.documents.filter(
            (document) => document.status === 'ACTIVE' && document.expires_on < today,
          );
          const counts = new Map<DocumentType, number>();
          for (const document of expired) {
            counts.set(document.type, (counts.get(document.type) ?? 0) + 1);
          }
          const expiredDocumentTypes = [...counts.entries()]
            .map(([type, count]) => ({ type, label: this.documentLabel(type), count }))
            .sort((left, right) => right.count - left.count);
          this.registrySummary.set({
            owners: data.owners.length,
            drivers: data.drivers.length,
            vehicles: data.vehicles.length,
            tukTuks: data.vehicles.filter((vehicle) => vehicle.type === 'TUK_TUK').length,
            cycloPousses: data.vehicles.filter((vehicle) => vehicle.type === 'CYCLO_POUSSE').length,
            nonCompliant:
              data.drivers.filter((driver) => driver.status === 'ACTIVE' && !driver.is_compliant)
                .length +
              data.vehicles.filter(
                (vehicle) => vehicle.status === 'ACTIVE' && vehicle.is_compliant === false,
              ).length,
            pending: [...data.owners, ...data.drivers, ...data.vehicles, ...data.documents].filter(
              (item) => item.status === 'PENDING',
            ).length,
            openReports: data.reports.filter(
              (report) => report.status === 'SUBMITTED' || report.status === 'IN_REVIEW',
            ).length,
            validDocuments: data.documents.filter(
              (document) => document.status === 'ACTIVE' && document.expires_on >= today,
            ).length,
            expiredDocuments: expired.length,
            inspections: data.inspections.count,
            issuedDocuments:
              data.issuedDocuments?.filter((document) => document.status === 'ISSUED').length ??
              null,
            expiredDocumentTypes,
          });
        },
        error: (error: unknown) =>
          this.registryError.set(
            this.errorMessage(error, 'Impossible de charger les totaux du registre.'),
          ),
      });
  }

  protected generateAssistantSummary(): void {
    const registry = this.registrySummary();
    const overview = this.overview();
    if (!registry || !overview) {
      this.assistantError.set('Les données du tableau de bord ne sont pas encore disponibles.');
      return;
    }

    const snapshot = {
      vehicles: registry.vehicles,
      tuk_tuk: registry.tukTuks,
      cyclo_pousse: registry.cycloPousses,
      drivers: registry.drivers,
      owners: registry.owners,
      non_compliant: registry.nonCompliant,
      pending: registry.pending,
      open_reports: registry.openReports,
      suspected_anomalies: this.anomalies()?.count ?? 0,
      expired_documents: registry.expiredDocumentTypes,
      compliance_in_period: {
        compliant: overview.compliant,
        non_compliant: overview.non_compliant,
        unknown: overview.unknown,
      },
    };

    this.assistantLoading.set(true);
    this.assistantError.set(null);
    this.aiApi
      .chat(
        `Rédige une synthèse administrative concise en français pour Mobi'501 à partir exclusivement de ces indicateurs vérifiés : ${JSON.stringify(snapshot)}. Priorise les autorisations d'exploitation expirées et les actions de régularisation. N'invente aucun chiffre, aucune cause et aucune culpabilité. Ne t'appuie pas sur les anciens comptages manuels de trafic.`,
      )
      .pipe(finalize(() => this.assistantLoading.set(false)))
      .subscribe({
        next: (run) => {
          if (run.answer?.trim()) this.assistantAnswer.set(run.answer.trim());
          else this.assistantError.set('MobiAssistant n’a renvoyé aucune synthèse.');
        },
        error: () =>
          this.assistantError.set(
            'MobiAssistant est indisponible. Les indicateurs du registre restent consultables.',
          ),
      });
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

  protected documentLabel(type: DocumentType): string {
    const labels: Partial<Record<DocumentType, string>> = {
      OPERATING_AUTHORIZATION: 'Autorisation d’exploitation',
      OPERATING_PERMIT: 'Exploitation',
      CAPACITY_CERTIFICATE: 'Capacité',
      INSURANCE: 'Assurance',
      INSPECTION: 'Visite technique',
      CONFORMITY: 'Conformité',
      REGISTRATION_CARD: 'Carte grise',
      VIGNETTE: 'Vignette',
      PATENTE: 'Patente',
      PURPLE_CARD: 'Carte violette',
    };
    return labels[type] ?? type.replaceAll('_', ' ').toLowerCase();
  }

  protected formatMonth(month: string): string {
    const date = new Date(`${month}-01T00:00:00`);
    return new Intl.DateTimeFormat('fr-FR', { month: 'short' }).format(date);
  }

  protected fleetLinePath(type: 'tuk_tuk' | 'cyclo_pousse'): string {
    const values = this.trends()?.fleet.map((point) => point[type]) ?? [];
    if (!values.length) return '';
    const points = this.trends()?.fleet ?? [];
    const maximum = Math.max(1, ...points.flatMap((point) => [point.tuk_tuk, point.cyclo_pousse]));
    const width = 400;
    const height = 150;
    const padding = 12;
    return values
      .map((value, index) => {
        const x =
          values.length === 1
            ? width / 2
            : padding + (index * (width - 2 * padding)) / (values.length - 1);
        const y = height - padding - (value / maximum) * (height - 2 * padding);
        return `${index === 0 ? 'M' : 'L'} ${x} ${y}`;
      })
      .join(' ');
  }

  protected fleetMonthX(index: number): number {
    const count = this.trends()?.fleet.length ?? 0;
    return count === 1 ? 212 : 20 + index * (390 / (count - 1));
  }

  protected inspectionMaximum(): number {
    const points = this.trends()?.inspections ?? [];
    return Math.max(
      1,
      ...points.flatMap((point) => [point.compliant, point.non_compliant, point.unknown]),
    );
  }

  protected inspectionBarHeight(value: number): number {
    return (value / this.inspectionMaximum()) * 120;
  }

  protected inspectionBarWidth(): number {
    const count = this.trends()?.inspections.length ?? 0;
    return count ? Math.min(13, 340 / count / 4) : 0;
  }

  protected inspectionBarX(index: number, group: number): number {
    const count = this.trends()?.inspections.length ?? 0;
    if (!count) return 0;
    const groupWidth = 350 / count;
    const barWidth = this.inspectionBarWidth();
    return 30 + index * groupWidth + (groupWidth - barWidth * 3) / 2 + group * barWidth;
  }

  protected inspectionMonthX(index: number): number {
    const count = this.trends()?.inspections.length ?? 0;
    return count ? 30 + index * (350 / count) + 175 / count : 0;
  }

  protected expiredDocumentWidth(value: number): number {
    const categories = this.registrySummary()?.expiredDocumentTypes ?? [];
    const maximum = Math.max(1, ...categories.map((category) => category.count));
    return (value / maximum) * 100;
  }

  protected complianceGradient(data: AnalyticsOverview): string {
    const total = data.compliant + data.non_compliant + data.unknown;
    if (total === 0) return 'conic-gradient(#d8dfdb 0% 100%)';
    const compliant = (data.compliant / total) * 100;
    const nonCompliant = compliant + (data.non_compliant / total) * 100;
    return `conic-gradient(#16a34a 0% ${compliant}%, #dc2626 ${compliant}% ${nonCompliant}%, #f59e0b ${nonCompliant}% 100%)`;
  }

  protected pulseRing(): string {
    const categories = this.pulse()?.category_distribution ?? [];
    const tuk = categories.find((item) => item.category === 'TUK_TUK')?.count ?? 0;
    const cyclo = categories.find((item) => item.category === 'CYCLO_POUSSE')?.count ?? 0;
    const unknown = categories.find((item) => item.category === 'UNKNOWN')?.count ?? 0;
    const total = tuk + cyclo + unknown;
    if (!total) return 'conic-gradient(#d8dfdb 0 100%)';
    const tukEnd = (tuk / total) * 100;
    const cycloEnd = tukEnd + (cyclo / total) * 100;
    return `conic-gradient(#d65f0b 0 ${tukEnd}%, #2f7774 ${tukEnd}% ${cycloEnd}%, #b8afa6 ${cycloEnd}% 100%)`;
  }

  protected pulseBarWidth(value: number, total: number): number {
    return total > 0 ? Math.max(0, Math.min(100, (value / total) * 100)) : 0;
  }

  protected pulseHourlyMaximum(): number {
    return Math.max(
      1,
      ...(this.pulse()?.hourly_activity ?? []).map(
        (hour) => hour.tuk_tuk + hour.cyclo_pousse + hour.unknown,
      ),
    );
  }

  protected pulseTrendPoints(type: 'tuk_tuk' | 'cyclo_pousse'): string {
    const points = this.pulse()?.trend ?? [];
    if (points.length < 2) return '';
    const maximum = Math.max(
      1,
      ...points.map((point) => point.tuk_tuk + point.cyclo_pousse + point.unknown),
    );
    return points
      .map((point, index) => {
        const x = (index / (points.length - 1)) * 390 + 5;
        const y = 130 - (point[type] / maximum) * 120;
        return `${x},${y}`;
      })
      .join(' ');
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
              this.errorMessage(error, 'Impossible de charger les indicateurs de conformité.'),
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
      .pipe(
        finalize(() => {
          if (requestId === this.driversRequestId) this.driversLoading.set(false);
        }),
      )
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

  private loadDashboardTrends(period: AnalyticsPeriod): void {
    const requestId = ++this.trendsRequestId;
    this.trendsLoading.set(true);
    this.trendsError.set(null);
    this.api
      .getDashboardTrends(period, this.activeZone())
      .pipe(
        finalize(() => {
          if (requestId === this.trendsRequestId) this.trendsLoading.set(false);
        }),
      )
      .subscribe({
        next: (result) => {
          if (requestId === this.trendsRequestId) this.trends.set(result);
        },
        error: (error: unknown) => {
          if (requestId === this.trendsRequestId) {
            this.trendsError.set(
              this.errorMessage(error, 'Impossible de charger les séries mensuelles.'),
            );
          }
        },
      });
  }

  private loadTraffic(period: AnalyticsPeriod): void {
    const requestId = ++this.trafficRequestId;
    this.traffic.set(null);
    this.trafficLoading.set(true);
    this.trafficError.set(null);
    this.api
      .getTraffic(period, this.activeZone() || undefined)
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
              this.errorMessage(error, 'Impossible de charger les observations de trafic.'),
            );
          }
        },
      });
  }

  private loadMobilityPulse(period: AnalyticsPeriod): void {
    const requestId = ++this.pulseRequestId;
    this.pulseLoading.set(true);
    this.pulseError.set(null);
    this.api
      .getMobilityPulse(period, { zone: this.activeZone() || undefined, granularity: 'day' })
      .pipe(
        finalize(() => {
          if (requestId === this.pulseRequestId) this.pulseLoading.set(false);
        }),
      )
      .subscribe({
        next: (result) => {
          if (requestId === this.pulseRequestId) this.pulse.set(result);
        },
        error: (error: unknown) => {
          if (requestId === this.pulseRequestId) {
            this.pulseError.set(
              this.errorMessage(error, 'Impossible de charger les contrôles Mobility Pulse.'),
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
              this.errorMessage(error, 'Impossible de charger les anomalies à vérifier.'),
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
    if (typeof message === 'string') return message;
    return fallback;
  }
}
