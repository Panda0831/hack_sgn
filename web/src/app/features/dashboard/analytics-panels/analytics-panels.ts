import { DatePipe } from '@angular/common';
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
  AnalyticsInspectionFrequency,
  AnalyticsOverview,
  AnalyticsPeriod,
  AnalyticsQuotaSimulation,
  AnalyticsTraffic,
  MobilityPulse,
} from '../../../core/analytics/analytics.models';

export type ThresholdBasis = 'inspections' | 'traffic' | 'fleet';
export type AlertLevel = 'warning' | 'critical';

export interface ConcentrationAlert {
  level: AlertLevel;
  title: string;
  observed: number;
  threshold: number;
  percent: number;
  summary: string;
}

type AnalyticsSection = 'overview' | 'carte' | 'pulse' | 'quotas' | 'ia';

function dateInputValue(value: Date): string {
  const year = value.getFullYear();
  const month = String(value.getMonth() + 1).padStart(2, '0');
  const day = String(value.getDate()).padStart(2, '0');
  return `${year}-${month}-${day}`;
}

const today = dateInputValue(new Date());
const initialPeriod: AnalyticsPeriod = { from: today, to: today };

@Component({
  selector: 'app-analytics-panels',
  imports: [DatePipe, ReactiveFormsModule, RouterLink],
  templateUrl: './analytics-panels.html',
  styleUrl: './analytics-panels.css',
})
export class AnalyticsPanels {
  private readonly api = inject(AnalyticsApiService);
  private readonly route = inject(ActivatedRoute);
  private readonly destroyRef = inject(DestroyRef);
  private overviewRequestId = 0;
  private driversRequestId = 0;
  private frequencyRequestId = 0;
  private heatmapRequestId = 0;
  private trafficRequestId = 0;
  private simulationRequestId = 0;
  private aiRequestId = 0;
  private pulseRequestId = 0;

  protected readonly filterForm = new FormGroup({
    from: new FormControl(initialPeriod.from, {
      nonNullable: true,
      validators: [Validators.required],
    }),
    to: new FormControl(initialPeriod.to, {
      nonNullable: true,
      validators: [Validators.required],
    }),
    zone: new FormControl('', { nonNullable: true }),
    source: new FormControl<AnalyticsHeatmapSource>('inspections', { nonNullable: true }),
    threshold: new FormControl<number | null>(null, {
      validators: [Validators.min(1)],
    }),
    thresholdBasis: new FormControl<ThresholdBasis>('inspections', {
      nonNullable: true,
    }),
    granularity: new FormControl<'day' | 'week' | 'month'>('day', { nonNullable: true }),
    category: new FormControl<'' | 'TUK_TUK' | 'CYCLO_POUSSE' | 'UNKNOWN'>('', {
      nonNullable: true,
    }),
    result: new FormControl<'' | 'COMPLIANT' | 'NON_COMPLIANT' | 'UNKNOWN'>('', {
      nonNullable: true,
    }),
  });
  protected readonly quotaForm = new FormGroup({
    proposedQuota: new FormControl<number | null>(null, {
      validators: [Validators.required, Validators.min(0)],
    }),
  });

  protected readonly activePeriod = signal<AnalyticsPeriod>(initialPeriod);
  protected readonly activeSection = signal<AnalyticsSection>('overview');
  protected readonly weekdays = ['Lun', 'Mar', 'Mer', 'Jeu', 'Ven', 'Sam', 'Dim'];
  protected readonly activeZone = signal<string | undefined>(undefined);
  protected readonly thresholdValue = signal<number | null>(null);
  protected readonly thresholdBasis = signal<ThresholdBasis>('inspections');

  protected readonly periodError = signal<string | null>(null);
  protected readonly quotaError = signal<string | null>(null);
  protected readonly overview = signal<AnalyticsOverview | null>(null);
  protected readonly drivers = signal<AnalyticsDrivers | null>(null);
  protected readonly inspectionFrequency = signal<AnalyticsInspectionFrequency | null>(null);
  protected readonly traffic = signal<AnalyticsTraffic | null>(null);
  protected readonly heatmap = signal<AnalyticsHeatmap | null>(null);
  protected readonly simulation = signal<AnalyticsQuotaSimulation | null>(null);
  protected readonly mobilityAi = signal<AiAgentRun | null>(null);
  protected readonly adviceAi = signal<AiAgentRun | null>(null);
  protected readonly pulse = signal<MobilityPulse | null>(null);

  protected readonly overviewLoading = signal(false);
  protected readonly driversLoading = signal(false);
  protected readonly frequencyLoading = signal(false);
  protected readonly trafficLoading = signal(false);
  protected readonly heatmapLoading = signal(false);
  protected readonly simulationLoading = signal(false);
  protected readonly aiLoading = signal(false);
  protected readonly pulseLoading = signal(false);
  protected readonly hasExportData = computed(
    () =>
      !!(
        this.overview() ||
        this.drivers() ||
        this.inspectionFrequency() ||
        this.traffic() ||
        this.heatmap()
      ),
  );

  protected readonly overviewError = signal<string | null>(null);
  protected readonly driversError = signal<string | null>(null);
  protected readonly frequencyError = signal<string | null>(null);
  protected readonly trafficError = signal<string | null>(null);
  protected readonly heatmapError = signal<string | null>(null);
  protected readonly simulationError = signal<string | null>(null);
  protected readonly aiError = signal<string | null>(null);
  protected readonly pulseError = signal<string | null>(null);

  protected readonly sortedPoints = computed<AnalyticsHeatmapFeature[]>(() => {
    const features = this.heatmap()?.features.features ?? [];
    return [...features].sort((a, b) => b.properties.count - a.properties.count);
  });

  protected readonly primaryHotspot = computed<AnalyticsHeatmapFeature | null>(
    () => this.sortedPoints()[0] ?? null,
  );

  protected readonly concentrationAlert = computed<ConcentrationAlert | null>(() => {
    const threshold = this.thresholdValue();
    if (threshold === null || !Number.isFinite(threshold) || threshold < 1) return null;

    const zone = this.activeZone();
    const zoneLabel = zone ? ` en zone « ${zone} »` : '';
    let observed: number;
    let unit: string;

    if (this.thresholdBasis() === 'fleet') {
      const ov = this.overview();
      if (!ov) return null;
      observed = ov.active_vehicles;
      unit = 'véhicules actifs';
    } else if (this.thresholdBasis() === 'traffic') {
      const traffic = this.traffic();
      if (!traffic || traffic.legacy_observations === 0) return null;
      observed = traffic.tuk_count + traffic.cyclo_count;
      unit = 'passages';
    } else {
      const frequency = this.inspectionFrequency();
      if (!frequency) return null;
      observed = frequency.zones.reduce((total, item) => total + item.total, 0);
      unit = 'contrôles';
    }

    const ratio = observed / threshold;
    if (ratio < 0.75) return null;
    const percent = Math.round(ratio * 100);
    const level: AlertLevel = ratio >= 1 ? 'critical' : 'warning';
    const title =
      level === 'critical'
        ? 'Seuil indicatif atteint ou dépassé'
        : 'Concentration élevée à vérifier';

    return {
      level,
      title,
      observed,
      threshold,
      percent,
      summary: `${this.formatNumber(observed)} / ${this.formatNumber(threshold)} ${unit} (${this.formatNumber(percent)} %${zoneLabel}).`,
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
    const { from, to, zone, source, threshold, thresholdBasis, granularity, category, result } =
      this.filterForm.getRawValue();
    if (this.filterForm.controls.from.invalid || this.filterForm.controls.to.invalid || from > to) {
      this.periodError.set(
        from > to
          ? 'La date de fin doit être postérieure ou égale à la date de début.'
          : 'Choisissez une date de début et une date de fin.',
      );
      return;
    }

    if (threshold !== null && (!Number.isInteger(threshold) || threshold < 1)) {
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
    this.clearQuotaSimulation();

    this.loadOverview(period, normalizedZone);
    this.loadDrivers(period, normalizedZone);
    this.loadInspectionFrequency(period, normalizedZone);
    this.loadTraffic(period, normalizedZone);
    this.loadHeatmap(period, source, normalizedZone);
    this.loadMobilityPulse(period, {
      granularity,
      category: category || undefined,
      result: result || undefined,
      zone: normalizedZone,
    });
  }

  protected setQuickPeriod(period: 'today' | 'week' | 'month'): void {
    const end = new Date();
    const start = new Date(end);
    if (period === 'week') {
      start.setDate(end.getDate() - ((end.getDay() + 6) % 7));
    } else if (period === 'month') {
      start.setDate(1);
    }
    this.filterForm.patchValue({
      from: dateInputValue(start),
      to: dateInputValue(end),
    });
    this.loadAnalytics();
  }

  protected percentage(value: number, max: number): number {
    return max > 0 ? Math.max(0, Math.min(100, (value / max) * 100)) : 0;
  }

  protected segmentPercent(
    item: { compliant: number; non_compliant: number; unknown: number },
    key: 'compliant' | 'non_compliant' | 'unknown',
  ): number {
    const total = item.compliant + item.non_compliant + item.unknown;
    return total > 0 ? (item[key] / total) * 100 : 0;
  }

  protected categoryRing(): string {
    const data = this.pulse()?.category_distribution ?? [];
    const tuk = data.find((item) => item.category === 'TUK_TUK')?.count ?? 0;
    const cyclo = data.find((item) => item.category === 'CYCLO_POUSSE')?.count ?? 0;
    const unknown = data.find((item) => item.category === 'UNKNOWN')?.count ?? 0;
    const total = tuk + cyclo + unknown;
    if (!total) return 'conic-gradient(#e9dfd5 0 100%)';
    const tukEnd = (tuk / total) * 100;
    const cycloEnd = tukEnd + (cyclo / total) * 100;
    return `conic-gradient(#db6b34 0 ${tukEnd}%, #2f7774 ${tukEnd}% ${cycloEnd}%, #c4b8aa ${cycloEnd}% 100%)`;
  }

  protected trendPoints(key: 'tuk_tuk' | 'cyclo_pousse'): string {
    const points = this.pulse()?.trend ?? [];
    const maximum = Math.max(1, ...points.map((item) => item.tuk_tuk + item.cyclo_pousse));
    if (points.length < 2) return '';
    return points
      .map((item, index) => {
        const x = (index / (points.length - 1)) * 100;
        const y = 96 - (item[key] / maximum) * 88;
        return `${x},${y}`;
      })
      .join(' ');
  }

  protected hourMaximum(): number {
    return Math.max(
      1,
      ...(this.pulse()?.hourly_activity ?? []).map(
        (item) => item.tuk_tuk + item.cyclo_pousse + item.unknown,
      ),
    );
  }

  protected heatmapOpacity(value: number): string {
    if (!value) return '#f4eee8';
    const maximum = Math.max(
      1,
      ...(this.pulse()?.weekday_hour_heatmap.cells ?? []).map(
        (cell) => cell.tuk_tuk + cell.cyclo_pousse + cell.unknown,
      ),
    );
    return `rgba(219, 107, 52, ${0.15 + (value / maximum) * 0.75})`;
  }

  protected heatmapTotal(
    cell: MobilityPulse['weekday_hour_heatmap']['cells'][number] | undefined,
  ): number {
    return cell ? cell.tuk_tuk + cell.cyclo_pousse + cell.unknown : 0;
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
    if (this.inspectionFrequency()) {
      for (const zoneResult of this.inspectionFrequency()!.zones) {
        rows.push([
          'Contrôles par zone',
          zoneResult.total,
          'contrôles',
          '',
          '',
          period.from,
          period.to,
          zoneResult.zone,
        ]);
        rows.push([
          'Contrôles tuk-tuk',
          zoneResult.tuk_tuk_count,
          'contrôles',
          '',
          '',
          period.from,
          period.to,
          zoneResult.zone,
        ]);
        rows.push([
          'Contrôles cyclo-pousse',
          zoneResult.cyclo_count,
          'contrôles',
          '',
          '',
          period.from,
          period.to,
          zoneResult.zone,
        ]);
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
    if (threshold !== null && Number.isInteger(threshold) && threshold >= 1) {
      this.thresholdValue.set(threshold);
    } else {
      this.thresholdValue.set(null);
    }
    this.thresholdBasis.set(this.filterForm.controls.thresholdBasis.value);
  }

  protected clearQuotaSimulation(): void {
    this.simulationRequestId += 1;
    this.simulationLoading.set(false);
    this.simulation.set(null);
    this.simulationError.set(null);
    this.quotaError.set(null);
    this.aiRequestId += 1;
    this.aiLoading.set(false);
    this.mobilityAi.set(null);
    this.adviceAi.set(null);
    this.aiError.set(null);
  }

  protected simulateQuota(): void {
    this.quotaForm.markAllAsTouched();
    const proposedQuota = this.quotaForm.controls.proposedQuota.value;
    if (proposedQuota === null || this.quotaForm.invalid || !Number.isInteger(proposedQuota)) {
      this.quotaError.set('Saisissez un quota entier positif ou nul.');
      return;
    }

    const requestId = ++this.simulationRequestId;
    const zone = this.activeZone();
    this.simulation.set(null);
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
    const quota =
      rawQuota !== null && Number.isInteger(rawQuota) && rawQuota >= 0 ? rawQuota : null;

    this.aiLoading.set(true);
    this.aiError.set(null);
    this.mobilityAi.set(null);
    this.adviceAi.set(null);

    let pending = quota === null ? 1 : 2;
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

    if (quota !== null) {
      this.api
        .interpretQuota(quota, zone, period)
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

  private loadInspectionFrequency(period: AnalyticsPeriod, zone?: string): void {
    const requestId = ++this.frequencyRequestId;
    this.inspectionFrequency.set(null);
    this.frequencyLoading.set(true);
    this.frequencyError.set(null);
    this.api
      .getInspectionFrequency(period, zone)
      .pipe(
        finalize(() => {
          if (requestId === this.frequencyRequestId) this.frequencyLoading.set(false);
        }),
      )
      .subscribe({
        next: (result) => {
          if (requestId === this.frequencyRequestId) this.inspectionFrequency.set(result);
        },
        error: (error: unknown) => {
          if (requestId === this.frequencyRequestId) {
            this.frequencyError.set(
              this.errorMessage(error, 'Impossible de charger la fréquence des contrôles.'),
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
              this.errorMessage(error, 'Impossible de charger les observations de trafic.'),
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

  private loadMobilityPulse(
    period: AnalyticsPeriod,
    options: {
      granularity: 'day' | 'week' | 'month';
      category?: 'TUK_TUK' | 'CYCLO_POUSSE' | 'UNKNOWN';
      zone?: string;
      result?: 'COMPLIANT' | 'NON_COMPLIANT' | 'UNKNOWN';
    },
  ): void {
    const requestId = ++this.pulseRequestId;
    this.pulse.set(null);
    this.pulseLoading.set(true);
    this.pulseError.set(null);
    this.api
      .getMobilityPulse(period, options)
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
              this.errorMessage(error, 'Impossible de charger les observations Mobility Pulse.'),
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
