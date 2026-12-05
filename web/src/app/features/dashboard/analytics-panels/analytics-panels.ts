import { HttpErrorResponse } from '@angular/common/http';
import { Component, computed, DestroyRef, inject, signal } from '@angular/core';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { finalize } from 'rxjs';
import { AnalyticsApiService } from '../../../core/analytics/analytics-api.service';
import {
  AiAgentRun,
  AnalyticsDrivers,
  AnalyticsHeatmap,
  AnalyticsHeatmapFeature,
  AnalyticsHeatmapSource,
  AnalyticsOverview,
  AnalyticsPeriod,
  AnalyticsQuotaSimulation,
  AnalyticsTraffic,
} from '../../../core/analytics/analytics.models';

export type ThresholdBasis = 'traffic' | 'fleet';
export type AlertLevel = 'normal' | 'warning' | 'critical';

export interface ConcentrationAlert {
  level: AlertLevel;
  title: string;
  observed: number;
  threshold: number;
  percent: number;
  summary: string;
  note: string;
}

type AnalyticsSection = 'overview' | 'carte' | 'pulse' | 'quotas' | 'ia';

@Component({
  selector: 'app-analytics-panels',
  imports: [ReactiveFormsModule, RouterLink],
  templateUrl: './analytics-panels.html',
  styleUrl: './analytics-panels.css',
})
export class AnalyticsPanels {
  private readonly api = inject(AnalyticsApiService);
  private readonly route = inject(ActivatedRoute);
  private readonly destroyRef = inject(DestroyRef);
  private overviewRequestId = 0;
  private driversRequestId = 0;
  private trafficRequestId = 0;
  private heatmapRequestId = 0;
  private simulationRequestId = 0;
  private aiRequestId = 0;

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
    threshold: new FormControl(200, {
      nonNullable: true,
      validators: [Validators.required, Validators.min(1)],
    }),
    thresholdBasis: new FormControl<ThresholdBasis>('traffic', {
      nonNullable: true,
    }),
  });
  protected readonly quotaForm = new FormGroup({
    proposedQuota: new FormControl(15, {
      nonNullable: true,
      validators: [Validators.required, Validators.min(0)],
    }),
  });

  protected readonly activePeriod = signal<AnalyticsPeriod>({
    from: '2026-12-01',
    to: '2026-12-04',
  });
  protected readonly activeSection = signal<AnalyticsSection>('overview');
  protected readonly activeZone = signal<string | undefined>(undefined);
  protected readonly thresholdValue = signal(200);
  protected readonly thresholdBasis = signal<ThresholdBasis>('traffic');

  protected readonly periodError = signal<string | null>(null);
  protected readonly quotaError = signal<string | null>(null);
  protected readonly overview = signal<AnalyticsOverview | null>(null);
  protected readonly drivers = signal<AnalyticsDrivers | null>(null);
  protected readonly traffic = signal<AnalyticsTraffic | null>(null);
  protected readonly heatmap = signal<AnalyticsHeatmap | null>(null);
  protected readonly simulation = signal<AnalyticsQuotaSimulation | null>(null);
  protected readonly mobilityAi = signal<AiAgentRun | null>(null);
  protected readonly adviceAi = signal<AiAgentRun | null>(null);

  protected readonly overviewLoading = signal(false);
  protected readonly driversLoading = signal(false);
  protected readonly trafficLoading = signal(false);
  protected readonly heatmapLoading = signal(false);
  protected readonly simulationLoading = signal(false);
  protected readonly aiLoading = signal(false);
  protected readonly hasExportData = computed(
    () => !!(this.overview() || this.drivers() || this.traffic() || this.heatmap()),
  );

  protected readonly overviewError = signal<string | null>(null);
  protected readonly driversError = signal<string | null>(null);
  protected readonly trafficError = signal<string | null>(null);
  protected readonly heatmapError = signal<string | null>(null);
  protected readonly simulationError = signal<string | null>(null);
  protected readonly aiError = signal<string | null>(null);

  protected readonly sortedPoints = computed<AnalyticsHeatmapFeature[]>(() => {
    const features = this.heatmap()?.features.features ?? [];
    return [...features].sort((a, b) => b.properties.count - a.properties.count);
  });

  protected readonly primaryHotspot = computed<AnalyticsHeatmapFeature | null>(
    () => this.sortedPoints()[0] ?? null,
  );

  protected readonly concentrationAlert = computed<ConcentrationAlert | null>(() => {
    const threshold = this.thresholdValue();
    if (!Number.isFinite(threshold) || threshold < 1) return null;

    const zone = this.activeZone();
    const zoneLabel = zone ? ` en zone « ${zone} »` : '';
    let observed: number;
    let unit: string;
    let context: string;

    if (this.thresholdBasis() === 'fleet') {
      const ov = this.overview();
      if (!ov) return null;
      observed = ov.active_vehicles;
      unit = 'véhicules actifs';
      context = 'parc actif déclaré sur la période';
    } else {
      const tr = this.traffic();
      if (!tr) return null;
      if ((tr.legacy_observations ?? 0) === 0) return null;
      observed = tr.tuk_count + tr.cyclo_count;
      unit = 'passages';
      context = `${this.formatNumber(tr.observed_minutes)} min observées`;
    }

    const ratio = observed / threshold;
    const percent = Math.round(ratio * 100);
    const level: AlertLevel = ratio >= 1 ? 'critical' : ratio >= 0.75 ? 'warning' : 'normal';
    const title =
      level === 'critical'
        ? 'Seuil indicatif atteint ou dépassé'
        : level === 'warning'
          ? 'Concentration élevée à vérifier'
          : 'Sous le seuil indicatif';

    return {
      level,
      title,
      observed,
      threshold,
      percent,
      summary: `${this.formatNumber(observed)} / ${this.formatNumber(threshold)} ${unit} (${this.formatNumber(percent)} % du seuil indicatif)${zoneLabel} · ${context}.`,
      note: 'Alerte indicative sans extrapolation ni blocage automatique des véhicules.',
    };
  });

  protected readonly actionHints = computed<string[]>(() => {
    const hints: string[] = [];
    const alert = this.concentrationAlert();
    const hotspot = this.primaryHotspot();
    const sim = this.simulation();

    if (alert && (alert.level === 'warning' || alert.level === 'critical')) {
      if (hotspot) {
        const [lon, lat] = hotspot.geometry.coordinates;
        hints.push(
          `Orienter les contrôles de conformité vers le point chaud principal (${this.formatCoordinate(lat)}° lat., ${this.formatCoordinate(lon)}° long. · ${this.formatNumber(hotspot.properties.count)} observations).`,
        );
      }
      hints.push(
        'Comparer les observations de trafic à plusieurs heures pour vérifier si la concentration est ponctuelle ou récurrente.',
      );
      hints.push(
        'Envisager un rééquilibrage des nouvelles autorisations vers les zones moins chargées (soumis à validation humaine).',
      );
    } else {
      hints.push(
        'Maintenir la veille périodique et comparer les relevés sur plusieurs créneaux horaires.',
      );
    }

    if (sim && sim.difference < 0) {
      hints.push(
        `Le parc actif dépasse le quota simulé de ${this.formatNumber(Math.abs(sim.difference))} véhicule(s) : ajuster le plafond ou étaler les renouvellements.`,
      );
    }
    return hints;
  });

  constructor() {
    this.route.paramMap.pipe(takeUntilDestroyed(this.destroyRef)).subscribe((params) => {
      const section = params.get('section');
      const allowedSections: AnalyticsSection[] = ['carte', 'pulse', 'quotas', 'ia'];
      this.activeSection.set(
        allowedSections.includes(section as AnalyticsSection)
          ? (section as AnalyticsSection)
          : 'overview',
      );
    });
    this.loadAnalytics();
  }

  protected isVisible(section: Exclude<AnalyticsSection, 'overview'>): boolean {
    return this.activeSection() === 'overview' || this.activeSection() === section;
  }

  protected loadAnalytics(): void {
    this.filterForm.markAllAsTouched();
    const { from, to, zone, source, threshold, thresholdBasis } = this.filterForm.getRawValue();
    if (this.filterForm.controls.from.invalid || this.filterForm.controls.to.invalid || from > to) {
      this.periodError.set(
        from > to
          ? 'La date de fin doit être postérieure ou égale à la date de début.'
          : 'Choisissez une date de début et une date de fin.',
      );
      return;
    }

    if (!Number.isInteger(threshold) || threshold < 1) {
      this.periodError.set('Saisissez un seuil indicatif entier supérieur ou égal à 1.');
      return;
    }

    this.periodError.set(null);
    const period = { from, to };
    const normalizedZone = zone.trim() || undefined;
    this.activePeriod.set(period);
    this.activeZone.set(normalizedZone);
    this.thresholdValue.set(threshold);
    this.thresholdBasis.set(thresholdBasis);

    this.loadOverview(period, normalizedZone);
    this.loadDrivers(period, normalizedZone);
    this.loadTraffic(period, normalizedZone);
    this.loadHeatmap(period, source, normalizedZone);
  }

  protected exportCsv(): void {
    const rows: Array<Array<string | number>> = [
      ['Indicateur', 'Valeur', 'Unité', 'Latitude', 'Longitude', 'Début', 'Fin', 'Zone'],
    ];
    const period = this.activePeriod();
    const zone = this.activeZone() ?? '';
    const addMetric = (label: string, value: number, unit: string) =>
      rows.push([label, value, unit, '', '', period.from, period.to, zone]);

    if (this.overview()) {
      const result = this.overview()!;
      addMetric('Véhicules actifs', result.active_vehicles, 'véhicules');
      addMetric('Véhicules conformes', result.compliant, 'véhicules');
      addMetric('Véhicules non conformes', result.non_compliant, 'véhicules');
      addMetric('Conformité inconnue', result.unknown, 'véhicules');
    }
    if (this.drivers()) {
      const result = this.drivers()!;
      addMetric('Chauffeurs actifs', result.active_drivers, 'chauffeurs');
      addMetric('Chauffeurs affectés', result.assigned_drivers, 'chauffeurs');
      addMetric('Chauffeurs conformes', result.compliant, 'chauffeurs');
      addMetric('Chauffeurs non conformes', result.non_compliant, 'chauffeurs');
      addMetric('Conformité chauffeur inconnue', result.unknown, 'chauffeurs');
    }
    if (this.traffic()) {
      const result = this.traffic()!;
      addMetric('Observations trafic', result.observations, 'observations');
      addMetric('Trafic fluide', result.traffic_levels?.FLUID ?? 0, 'observations');
      addMetric('Trafic normal', result.traffic_levels?.NORMAL ?? 0, 'observations');
      addMetric('Trafic dense', result.traffic_levels?.DENSE ?? 0, 'observations');
      addMetric('Trafic bloqué', result.traffic_levels?.BLOCKED ?? 0, 'observations');
      if ((result.legacy_observations ?? 0) > 0) {
        addMetric('Passages tuk-tuk (anciens comptages)', result.tuk_count, 'passages');
        addMetric('Passages cyclo-pousse (anciens comptages)', result.cyclo_count, 'passages');
        addMetric('Minutes observées (anciens comptages)', result.observed_minutes, 'minutes');
      }
    }
    for (const point of this.sortedPoints()) {
      rows.push([
        'Point heatmap',
        point.properties.count,
        'observations',
        point.geometry.coordinates[1],
        point.geometry.coordinates[0],
        period.from,
        period.to,
        zone,
      ]);
    }

    const csv = `\uFEFF${rows.map((row) => row.map((cell) => this.csvCell(cell)).join(';')).join('\r\n')}`;
    const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }));
    const link = document.createElement('a');
    link.href = url;
    link.download = `mobi501-analytics_${period.from}_${period.to}.csv`;
    link.hidden = true;
    document.body.append(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 0);
  }

  protected updateThresholdPreview(): void {
    const threshold = this.filterForm.controls.threshold.value;
    if (Number.isInteger(threshold) && threshold >= 1) {
      this.thresholdValue.set(threshold);
    }
    this.thresholdBasis.set(this.filterForm.controls.thresholdBasis.value);
  }

  protected simulateQuota(): void {
    this.quotaForm.markAllAsTouched();
    const proposedQuota = this.quotaForm.controls.proposedQuota.value;
    if (this.quotaForm.invalid || !Number.isInteger(proposedQuota)) {
      this.quotaError.set('Saisissez un quota entier positif ou nul.');
      return;
    }

    const requestId = ++this.simulationRequestId;
    const zone = this.activeZone();
    this.simulationLoading.set(true);
    this.simulationError.set(null);
    this.api
      .simulateQuota(proposedQuota, zone)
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

  protected requestAiInterpretation(): void {
    const requestId = ++this.aiRequestId;
    const period = this.activePeriod();
    const zone = this.activeZone();
    const rawQuota = this.quotaForm.controls.proposedQuota.value;
    const quota = Number.isInteger(rawQuota) && rawQuota >= 0 ? rawQuota : 15;

    this.aiLoading.set(true);
    this.aiError.set(null);
    this.mobilityAi.set(null);
    this.adviceAi.set(null);

    let pending = 2;
    let firstError: string | null = null;
    const done = () => {
      pending -= 1;
      if (pending === 0 && requestId === this.aiRequestId) {
        this.aiLoading.set(false);
        if (!this.mobilityAi() && !this.adviceAi() && firstError) {
          this.aiError.set(firstError);
        }
      }
    };

    this.api
      .interpretMobility(period, zone)
      .pipe(finalize(done))
      .subscribe({
        next: (run) => {
          if (requestId === this.aiRequestId) this.mobilityAi.set(run);
        },
        error: (error: unknown) => {
          firstError ??= this.aiErrorMessage(error);
        },
      });

    this.api
      .interpretQuota(quota, zone)
      .pipe(finalize(done))
      .subscribe({
        next: (run) => {
          if (requestId === this.aiRequestId) this.adviceAi.set(run);
        },
        error: (error: unknown) => {
          firstError ??= this.aiErrorMessage(error);
        },
      });
  }

  protected points(): AnalyticsHeatmapFeature[] {
    return this.sortedPoints();
  }

  protected formatNumber(value: number): string {
    return new Intl.NumberFormat('fr-FR').format(value);
  }

  protected formatCoordinate(value: number): string {
    return value.toFixed(4);
  }

  private csvCell(value: string | number): string {
    if (typeof value === 'number') return String(value);
    const safeValue = /^[=+\-@\t\r]/.test(value) ? `'${value}` : value;
    return `"${safeValue.replaceAll('"', '""')}"`;
  }

  private loadOverview(period: AnalyticsPeriod, zone?: string): void {
    const requestId = ++this.overviewRequestId;
    this.overview.set(null);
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

  private loadDrivers(period: AnalyticsPeriod, zone?: string): void {
    const requestId = ++this.driversRequestId;
    this.drivers.set(null);
    this.driversLoading.set(true);
    this.driversError.set(null);
    this.api
      .getDrivers(period, zone)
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
              this.errorMessage(error, 'Impossible de charger les statistiques des conducteurs.'),
            );
          }
        },
      });
  }

  private loadTraffic(period: AnalyticsPeriod, zone?: string): void {
    const requestId = ++this.trafficRequestId;
    this.traffic.set(null);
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

  private loadHeatmap(
    period: AnalyticsPeriod,
    source: AnalyticsHeatmapSource,
    zone?: string,
  ): void {
    const requestId = ++this.heatmapRequestId;
    this.heatmap.set(null);
    this.heatmapLoading.set(true);
    this.heatmapError.set(null);
    this.api
      .getHeatmap(period, source, zone)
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

  private aiErrorMessage(error: unknown): string {
    if (error instanceof HttpErrorResponse && error.status === 503) {
      return 'Service IA indisponible (clé ou fournisseur non configuré) — l’analyse déterministe et la simulation restent opérationnelles.';
    }
    return this.errorMessage(error, 'Impossible de récupérer l’interprétation IA.');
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
