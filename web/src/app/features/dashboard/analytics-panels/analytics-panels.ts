import { HttpErrorResponse } from '@angular/common/http';
import {
  Component,
  computed,
  DestroyRef,
  effect,
  ElementRef,
  inject,
  signal,
  viewChild,
} from '@angular/core';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import * as L from 'leaflet';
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

type OsmRoadFeature = {
  type: 'Feature';
  id: string;
  geometry: { type: 'LineString'; coordinates: Array<[number, number]> };
  properties: { highway: string; name: string | null };
};

type MappedRoad = OsmRoadFeature & {
  count: number;
  tuk_tuk: number;
  cyclo_pousse: number;
  unknown: number;
};

type MapCategory = 'all' | 'tuk_tuk' | 'cyclo_pousse';

const TOAMASINA_CENTER: L.LatLngTuple = [-18.15, 49.41];
const TOAMASINA_INITIAL_ZOOM = 13;
const ROAD_SNAP_DISTANCE_METERS = 90;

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
  protected readonly mapHost = viewChild<ElementRef<HTMLDivElement>>('mapHost');
  private mapInstance: L.Map | null = null;
  private roadLayer: L.LayerGroup | null = null;
  private pointLayer: L.LayerGroup | null = null;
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
  protected readonly mapCategory = signal<MapCategory>('all');
  protected readonly activeZone = signal<string | undefined>(undefined);
  protected readonly thresholdValue = signal(200);
  protected readonly thresholdBasis = signal<ThresholdBasis>('traffic');

  protected readonly periodError = signal<string | null>(null);
  protected readonly quotaError = signal<string | null>(null);
  protected readonly overview = signal<AnalyticsOverview | null>(null);
  protected readonly drivers = signal<AnalyticsDrivers | null>(null);
  protected readonly traffic = signal<AnalyticsTraffic | null>(null);
  protected readonly heatmap = signal<AnalyticsHeatmap | null>(null);
  protected readonly roadNetwork = signal<OsmRoadFeature[]>([]);
  protected readonly simulation = signal<AnalyticsQuotaSimulation | null>(null);
  protected readonly mobilityAi = signal<AiAgentRun | null>(null);
  protected readonly adviceAi = signal<AiAgentRun | null>(null);

  protected readonly overviewLoading = signal(false);
  protected readonly driversLoading = signal(false);
  protected readonly trafficLoading = signal(false);
  protected readonly heatmapLoading = signal(false);
  protected readonly roadNetworkLoading = signal(false);
  protected readonly simulationLoading = signal(false);
  protected readonly aiLoading = signal(false);
  protected readonly hasExportData = computed(
    () => !!(this.overview() || this.drivers() || this.traffic() || this.heatmap()),
  );

  protected readonly overviewError = signal<string | null>(null);
  protected readonly driversError = signal<string | null>(null);
  protected readonly trafficError = signal<string | null>(null);
  protected readonly heatmapError = signal<string | null>(null);
  protected readonly roadNetworkError = signal<string | null>(null);
  protected readonly simulationError = signal<string | null>(null);
  protected readonly aiError = signal<string | null>(null);

  protected readonly sortedPoints = computed<AnalyticsHeatmapFeature[]>(() => {
    const features = this.heatmap()?.features.features ?? [];
    return [...features].sort((a, b) => b.properties.count - a.properties.count);
  });

  protected readonly primaryHotspot = computed<AnalyticsHeatmapFeature | null>(
    () => this.sortedPoints()[0] ?? null,
  );

  protected readonly mapZoom = signal(TOAMASINA_INITIAL_ZOOM);
  protected readonly mapHotspot = computed<AnalyticsHeatmapFeature | null>(() => {
    const points = this.sortedPoints();
    const maximum = Math.max(0, ...points.map((point) => this.selectedCount(point.properties)));
    return points.find((point) => this.selectedCount(point.properties) === maximum && maximum > 0) ?? null;
  });
  protected readonly mappedRoads = computed<MappedRoad[]>(() => this.matchPointsToRoads());
  protected readonly busiestRoad = computed<MappedRoad | null>(() => {
    const activeRoads = this.mappedRoads().filter((road) => this.selectedCount(road) > 0);
    return activeRoads.sort((a, b) => this.selectedCount(b) - this.selectedCount(a))[0] ?? null;
  });
  protected readonly busiestRoadCount = computed(() =>
    Math.max(1, ...this.mappedRoads().map((road) => this.selectedCount(road))),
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

  private readonly mapHostEffect = effect(() => {
    const host = this.mapHost()?.nativeElement;
    if (host && !this.mapInstance) this.initializeMap(host);
  });

  private readonly mapLayerEffect = effect(() => {
    const roads = this.mappedRoads();
    const points = this.sortedPoints();
    const hotspot = this.mapHotspot();
    this.mapCategory();
    if (this.mapInstance) this.renderMapLayers(roads, points, hotspot);
  });

  private readonly mapVisibilityEffect = effect(() => {
    const section = this.activeSection();
    if (section === 'overview' || section === 'carte') {
      queueMicrotask(() => this.mapInstance?.invalidateSize());
    }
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
    this.loadRoadNetwork();
  }

  protected resetMapView(): void {
    this.mapInstance?.setView(TOAMASINA_CENTER, TOAMASINA_INITIAL_ZOOM);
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

  protected setMapCategory(category: MapCategory): void {
    this.mapCategory.set(category);
  }

  private initializeMap(host: HTMLDivElement): void {
    const map = L.map(host, {
      center: TOAMASINA_CENTER,
      zoom: TOAMASINA_INITIAL_ZOOM,
      minZoom: 10,
      maxZoom: 19,
      zoomSnap: 0.5,
      zoomControl: false,
    });
    this.mapInstance = map;
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19,
      attribution:
        '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    }).addTo(map);
    L.control
      .zoom({ position: 'topright', zoomInTitle: 'Zoomer', zoomOutTitle: 'Dézoomer' })
      .addTo(map);
    this.roadLayer = L.layerGroup().addTo(map);
    this.pointLayer = L.layerGroup().addTo(map);
    map.on('zoomend', () => this.mapZoom.set(map.getZoom()));
    this.mapZoom.set(map.getZoom());
    this.renderMapLayers(this.mappedRoads(), this.sortedPoints(), this.mapHotspot());
    queueMicrotask(() => map.invalidateSize());
  }

  private renderMapLayers(
    roads: MappedRoad[],
    points: AnalyticsHeatmapFeature[],
    hotspot: AnalyticsHeatmapFeature | null,
  ): void {
    const roadLayer = this.roadLayer;
    const pointLayer = this.pointLayer;
    if (!roadLayer || !pointLayer) return;

    roadLayer.clearLayers();
    for (const road of roads) {
      const coordinates = road.geometry.coordinates.map(
        ([longitude, latitude]): L.LatLngTuple => [latitude, longitude],
      );
      L.polyline(coordinates, {
        className: 'mobility-map__road',
        color: this.roadColor(road),
        weight: this.roadWidth(road),
        opacity: road.count ? 0.88 : 0.32,
        lineCap: 'round',
        lineJoin: 'round',
      })
        .bindTooltip(this.roadDescription(road))
        .addTo(roadLayer);
    }

    pointLayer.clearLayers();
    const maximum = Math.max(1, ...points.map((point) => this.selectedCount(point.properties)));
    for (const point of points) {
      const [longitude, latitude] = point.geometry.coordinates;
      const isHotspot = point === hotspot;
      const location: L.LatLngTuple = [latitude, longitude];
      const radius = this.mapRadius(point.properties);
      if (isHotspot) {
        L.circleMarker(location, {
          className: 'mobility-map__hotspot-halo',
          radius: radius + 10,
          color: '#bd493d',
          weight: 1,
          fillColor: '#bd493d',
          fillOpacity: 0.2,
          interactive: false,
        }).addTo(pointLayer);
      }
      const marker = L.circleMarker(location, {
        className: 'mobility-map__point',
        radius,
        color: isHotspot ? '#8d302b' : '#fff',
        weight: isHotspot ? 3 : 2,
        fillColor: this.intensityColor(this.selectedCount(point.properties), maximum),
        fillOpacity: 0.92,
      }).bindPopup(this.mapPointPopup(point, isHotspot));
      if (isHotspot) {
        marker.bindTooltip(`Point chaud · ${this.formatNumber(point.properties.count)} obs.`, {
          permanent: true,
          direction: 'top',
          offset: [0, -radius],
          className: 'mobility-map__hotspot-label',
        });
      }
      marker.addTo(pointLayer);
    }
  }

  private mapPointPopup(point: AnalyticsHeatmapFeature, isHotspot: boolean): HTMLElement {
    const content = document.createElement('div');
    const title = document.createElement('strong');
    title.textContent = isHotspot ? 'Point chaud principal' : 'Point d’observation';
    const description = document.createElement('p');
    description.textContent = this.pointDescription(point.properties);
    content.append(title, description);
    return content;
  }

  ngOnDestroy(): void {
    this.mapInstance?.remove();
    this.mapInstance = null;
  }

  protected roadColor(road: MappedRoad): string {
    const count = this.selectedCount(road);
    return count ? this.intensityColor(count, this.busiestRoadCount()) : '#c9d1cb';
  }

  protected roadWidth(road: MappedRoad): number {
    const baseWidth =
      road.properties.highway === 'primary'
        ? 3.2
        : road.properties.highway === 'secondary'
          ? 2.5
          : road.properties.highway === 'tertiary'
            ? 1.9
            : 1.2;
    const count = this.selectedCount(road);
    return baseWidth + (count ? Math.sqrt(count / this.busiestRoadCount()) * 2.2 : 0);
  }

  protected roadDescription(road: MappedRoad): string {
    const name = road.properties.name ?? `Route ${road.properties.highway}`;
    return `${name} : ${this.pointDescription(road)}`;
  }

  protected roadSelectedCount(road: MappedRoad): number {
    return this.selectedCount(road);
  }

  protected mapColor(
    counts: Pick<MappedRoad, 'count' | 'tuk_tuk' | 'cyclo_pousse'>,
  ): string {
    const maximum = Math.max(
      1,
      ...this.sortedPoints().map((point) => this.selectedCount(point.properties)),
    );
    const count = this.selectedCount(counts);
    return count ? this.intensityColor(count, maximum) : '#c9d1cb';
  }

  protected mapRadius(
    counts: Pick<MappedRoad, 'count' | 'tuk_tuk' | 'cyclo_pousse'>,
  ): number {
    const maximum = Math.max(
      1,
      ...this.sortedPoints().map((point) => this.selectedCount(point.properties)),
    );
    return 7 + Math.sqrt(this.selectedCount(counts) / maximum) * 13;
  }

  protected pointDescription(
    counts:
      | AnalyticsHeatmapFeature['properties']
      | Pick<MappedRoad, 'count' | 'tuk_tuk' | 'cyclo_pousse' | 'unknown'>,
  ): string {
    return `${this.formatNumber(counts.count)} observations : ${this.formatNumber(counts.tuk_tuk)} tuk-tuk, ${this.formatNumber(counts.cyclo_pousse)} cyclo-pousse, ${this.formatNumber(counts.unknown)} catégorie inconnue.`;
  }

  private selectedCount(
    counts: Pick<MappedRoad, 'count' | 'tuk_tuk' | 'cyclo_pousse'>,
  ): number {
    const category = this.mapCategory();
    return category === 'tuk_tuk'
      ? counts.tuk_tuk
      : category === 'cyclo_pousse'
        ? counts.cyclo_pousse
        : counts.count;
  }

  private intensityColor(count: number, maximum: number): string {
    const share = count / maximum;
    if (share >= 0.6) return '#bd493d';
    if (share >= 0.25) return '#d58a26';
    return '#347b72';
  }

  private loadRoadNetwork(): void {
    this.roadNetworkLoading.set(true);
    this.roadNetworkError.set(null);
    void import('../../../../assets/data/toamasina-roads.json')
      .then(({ default: network }) =>
        this.roadNetwork.set(
          network.features.map(
            (feature): OsmRoadFeature => ({
              type: 'Feature',
              id: feature.id,
              geometry: {
                type: 'LineString',
                coordinates: feature.geometry.coordinates.map(
                  ([longitude, latitude]): [number, number] => [longitude, latitude],
                ),
              },
              properties: {
                highway: feature.properties.highway,
                name: feature.properties.name,
              },
            }),
          ),
        ),
      )
      .catch(() =>
        this.roadNetworkError.set(
          'Le réseau de rues OpenStreetMap ne peut pas être chargé. Les points GPS restent visibles.',
        ),
      )
      .finally(() => this.roadNetworkLoading.set(false));
  }

  private matchPointsToRoads(): MappedRoad[] {
    const roads = this.roadNetwork();
    const pointFeatures = this.heatmap()?.features.features ?? [];
    const totals = new Map<string, Omit<MappedRoad, keyof OsmRoadFeature>>();
    for (const point of pointFeatures) {
      const closest = this.closestRoad(point.geometry.coordinates, roads);
      if (!closest || closest.distance > ROAD_SNAP_DISTANCE_METERS) continue;
      const current = totals.get(closest.road.id) ?? {
        count: 0,
        tuk_tuk: 0,
        cyclo_pousse: 0,
        unknown: 0,
      };
      current.count += point.properties.count;
      current.tuk_tuk += point.properties.tuk_tuk;
      current.cyclo_pousse += point.properties.cyclo_pousse;
      current.unknown += point.properties.unknown;
      totals.set(closest.road.id, current);
    }

    return roads.map((road) => ({
      ...road,
      ...(totals.get(road.id) ?? { count: 0, tuk_tuk: 0, cyclo_pousse: 0, unknown: 0 }),
    }));
  }

  private closestRoad(
    coordinate: [number, number],
    roads: OsmRoadFeature[],
  ): { road: OsmRoadFeature; distance: number } | null {
    const [longitude, latitude] = coordinate;
    const longitudeScale = 111_320 * Math.cos((-18.15 * Math.PI) / 180);
    const pointX = longitude * longitudeScale;
    const pointY = latitude * 110_574;
    let closest: { road: OsmRoadFeature; distance: number } | null = null;

    for (const road of roads) {
      const coordinates = road.geometry.coordinates;
      for (let index = 1; index < coordinates.length; index += 1) {
        const [startLongitude, startLatitude] = coordinates[index - 1];
        const [endLongitude, endLatitude] = coordinates[index];
        const startX = startLongitude * longitudeScale;
        const startY = startLatitude * 110_574;
        const dx = endLongitude * longitudeScale - startX;
        const dy = endLatitude * 110_574 - startY;
        const lengthSquared = dx * dx + dy * dy;
        const ratio = lengthSquared
          ? Math.max(
              0,
              Math.min(1, ((pointX - startX) * dx + (pointY - startY) * dy) / lengthSquared),
            )
          : 0;
        const distance = Math.hypot(pointX - startX - ratio * dx, pointY - startY - ratio * dy);
        if (!closest || distance < closest.distance) closest = { road, distance };
      }
    }
    return closest;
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
