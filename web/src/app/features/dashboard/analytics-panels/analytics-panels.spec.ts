import { HttpErrorResponse } from '@angular/common/http';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { of, throwError } from 'rxjs';
import { vi } from 'vitest';
import { AnalyticsApiService } from '../../../core/analytics/analytics-api.service';
import { AnalyticsPanels } from './analytics-panels';

function dateInputValue(value: Date): string {
  const year = value.getFullYear();
  const month = String(value.getMonth() + 1).padStart(2, '0');
  const day = String(value.getDate()).padStart(2, '0');
  return `${year}-${month}-${day}`;
}

describe('AnalyticsPanels', () => {
  const today = dateInputValue(new Date());
  const period = { from: today, to: today };
  let api: {
    getOverview: ReturnType<typeof vi.fn>;
    getDrivers: ReturnType<typeof vi.fn>;
    getInspectionFrequency: ReturnType<typeof vi.fn>;
    getTraffic: ReturnType<typeof vi.fn>;
    getHeatmap: ReturnType<typeof vi.fn>;
    getMobilityPulse: ReturnType<typeof vi.fn>;
    simulateQuota: ReturnType<typeof vi.fn>;
    interpretMobility: ReturnType<typeof vi.fn>;
    interpretQuota: ReturnType<typeof vi.fn>;
  };
  let fixture: ComponentFixture<AnalyticsPanels>;

  beforeEach(async () => {
    api = {
      getOverview: vi.fn().mockReturnValue(
        of({
          period,
          limitations: [],
          active_vehicles: 12,
          compliant: 8,
          non_compliant: 2,
          unknown: 2,
        }),
      ),
      getDrivers: vi.fn().mockReturnValue(
        of({
          period,
          limitations: [],
          active_drivers: 9,
          assigned_drivers: 7,
          compliant: 6,
          non_compliant: 2,
          unknown: 1,
        }),
      ),
      getInspectionFrequency: vi.fn().mockReturnValue(
        of({
          period,
          limitations: [],
          zones: [
            {
              zone: 'centre',
              tuk_tuk_count: 90,
              cyclo_count: 60,
              unidentified_count: 0,
              total: 150,
            },
          ],
        }),
      ),
      getTraffic: vi.fn().mockReturnValue(
        of({
          period,
          limitations: [],
          observations: 0,
          legacy_observations: 0,
          tuk_count: 0,
          cyclo_count: 0,
          observed_minutes: 0,
          traffic_levels: { FLUID: 0, NORMAL: 0, DENSE: 0, BLOCKED: 0 },
        }),
      ),
      getHeatmap: vi.fn().mockReturnValue(
        of({
          period,
          limitations: [],
          source: 'inspections',
          features: {
            type: 'FeatureCollection',
            features: [
              {
                type: 'Feature',
                geometry: { type: 'Point', coordinates: [49.41, -18.16] },
                properties: { count: 20, tuk_tuk: 12, cyclo_pousse: 7, unknown: 1 },
              },
              {
                type: 'Feature',
                geometry: { type: 'Point', coordinates: [49.4, -18.15] },
                properties: { count: 130, tuk_tuk: 70, cyclo_pousse: 50, unknown: 10 },
              },
            ],
          },
        }),
      ),
      getMobilityPulse: vi.fn().mockReturnValue(
        of({
          period,
          last_updated_at: '2026-12-04T09:00:00Z',
          filters: {
            granularity: 'day',
            category: null,
            zone: null,
            result: null,
          },
          summary: {
            total_controls: 4,
            tuk_tuk_controls: 2,
            cyclo_pousse_controls: 1,
            unknown_category_controls: 1,
            unique_vehicles: 2,
            top_zone: 'centre',
            top_road_axis: null,
            peak_observed_hour: 10,
          },
          category_distribution: [
            { category: 'TUK_TUK', label: 'Tuk-tuk', count: 2 },
            { category: 'CYCLO_POUSSE', label: 'Cyclo-pousse', count: 1 },
            { category: 'UNKNOWN', label: 'Catégorie inconnue', count: 1 },
          ],
          trend: [
            { period: '2026-12-01', tuk_tuk: 1, cyclo_pousse: 0, unknown: 0 },
            { period: '2026-12-02', tuk_tuk: 1, cyclo_pousse: 1, unknown: 1 },
          ],
          hourly_activity: Array.from({ length: 24 }, (_, hour) => ({
            hour,
            tuk_tuk: hour === 10 ? 2 : 0,
            cyclo_pousse: hour === 10 ? 1 : 0,
            unknown: hour === 10 ? 1 : 0,
          })),
          zone_concentration: [{ zone: 'centre', total: 3, tuk_tuk: 2, cyclo_pousse: 1 }],
          road_axes: [],
          compliance_by_category: [
            {
              category: 'TUK_TUK',
              label: 'Tuk-tuk',
              compliant: 1,
              non_compliant: 1,
              unknown: 0,
              determined: 2,
              compliance_rate: 50,
            },
          ],
          non_compliance_reasons: [{ code: 'DOCUMENT_EXPIRED', count: 1 }],
          weekday_hour_heatmap: {
            period,
            observed_days: 1,
            data_available: true,
            cells: Array.from({ length: 7 * 24 }, (_, index) => ({
              weekday: Math.floor(index / 24),
              hour: index % 24,
              tuk_tuk: index === 10 ? 2 : 0,
              cyclo_pousse: index === 10 ? 1 : 0,
              unknown: index === 10 ? 1 : 0,
            })),
          },
          fleet_coverage: [
            {
              category: 'TUK_TUK',
              label: 'Tuk-tuk',
              controlled_unique: 2,
              active_fleet: 10,
              reference_date: '2026-12-04',
              coverage_rate: 20,
            },
          ],
          controls_vs_unique_vehicles: [
            { category: 'TUK_TUK', label: 'Tuk-tuk', controls: 2, unique_vehicles: 1 },
          ],
          non_compliance_by_zone: [
            {
              zone: 'centre',
              non_compliant: 1,
              determined: 2,
              unknown: 0,
              rate: 50,
              small_sample: true,
            },
          ],
          compliance_trend: [
            {
              period: '2026-12-01',
              category: 'TUK_TUK',
              compliant: 1,
              non_compliant: 0,
              determined: 1,
              rate: 100,
            },
          ],
          limitations: [],
        }),
      ),
      simulateQuota: vi.fn().mockReturnValue(
        of({
          zone: 'centre',
          current_active: 12,
          proposed_quota: 15,
          difference: 3,
          limitations: ['Scénario arithmétique, pas une recommandation automatique.'],
        }),
      ),
      interpretMobility: vi.fn().mockReturnValue(
        of({
          id: 'run-mob',
          agent: 'MobiPulse',
          status: 'COMPLETED',
          answer: '150 passages observés sur 15 minutes.',
          sources: ['traffic_counts:1'],
          limitations: ['Aucune extrapolation.'],
          created_at: '2026-12-04T09:00:00Z',
        }),
      ),
      interpretQuota: vi.fn().mockReturnValue(
        of({
          id: 'run-adv',
          agent: 'MobiAdvisor',
          status: 'COMPLETED',
          answer: 'Marge arithmétique de +3 véhicules.',
          sources: ['vehicles:12'],
          limitations: ['Scénario arithmétique.'],
          created_at: '2026-12-04T09:00:00Z',
        }),
      ),
    };
    await TestBed.configureTestingModule({
      imports: [AnalyticsPanels],
      providers: [
        provideRouter([]),
        { provide: AnalyticsApiService, useValue: api },
      ],
    }).compileComponents();

    fixture = TestBed.createComponent(AnalyticsPanels);
    fixture.detectChanges();
  });

  it('loads current-period analytics and applies a user-provided threshold', async () => {
    expect(api.getOverview).toHaveBeenCalledWith(period, undefined);
    expect(api.getDrivers).toHaveBeenCalledWith(period, undefined);
    expect(api.getInspectionFrequency).toHaveBeenCalledWith(period, undefined);
    expect(api.getHeatmap).toHaveBeenCalledWith(period, 'inspections', undefined);
    expect(api.getMobilityPulse).toHaveBeenCalledWith(period, {
      granularity: 'day',
      category: undefined,
      result: undefined,
      zone: undefined,
    });
    let content = fixture.nativeElement.textContent as string;
    const zoneCard = fixture.nativeElement.querySelector('.zone-analysis-card') as HTMLElement;
    expect(content).not.toContain('12 véhicules actifs');
    expect(content).not.toContain('9 conducteurs actifs');
    expect(content).toContain('Carte des contrôles');
    expect(content).toContain('130 observations');
    expect(content).toContain('49.4000° long.');
    expect(zoneCard.querySelector('#analytics-panels-title')?.textContent).toContain(
      'Mobilité & IA',
    );
    expect(zoneCard.querySelector('.analytics-filters')).toBeTruthy();
    expect(zoneCard.textContent).not.toContain('Données d’observation réelles uniquement');
    expect(fixture.nativeElement.querySelector('.analytics-tabs')).toBeTruthy();
    expect(fixture.nativeElement.querySelector('a[href="/mobilite-ia/carte"]')).toBeTruthy();
    expect(content).toContain('Point de contrôle le plus fréquent');
    expect(content).toContain('Toamasina · densité des contrôles');
    const map = fixture.nativeElement.querySelector('.mobility-map') as HTMLDivElement;
    expect(map.querySelector('.leaflet-control-zoom-in')).not.toBeNull();
    expect(map.querySelector('.mobility-map__hotspot-label')).not.toBeNull();
    const zoomIn = map.querySelector('.leaflet-control-zoom-in') as HTMLAnchorElement;
    const initialZoom = Number(
      fixture.nativeElement.querySelector('.mobility-map__zoom-level').textContent.match(/[\d.]+/)?.[0],
    );
    zoomIn.click();
    fixture.detectChanges();
    const zoomAfterClick = Number(
      fixture.nativeElement.querySelector('.mobility-map__zoom-level').textContent.match(/[\d.]+/)?.[0],
    );
    expect(zoomAfterClick).toBeGreaterThan(initialZoom);
    const resetMap = fixture.nativeElement.querySelector('.mobility-map-controls button') as HTMLButtonElement;
    resetMap.click();
    fixture.detectChanges();
    expect(fixture.nativeElement.querySelector('.mobility-map__zoom-level').textContent).toContain('13');
    await vi.waitFor(() => {
      fixture.detectChanges();
      expect(fixture.nativeElement.querySelector('.mobility-map__road')).not.toBeNull();
    });
    content = fixture.nativeElement.textContent as string;

    const cycloButton = fixture.nativeElement.querySelector(
      '.mobility-map-modes button:last-child',
    ) as HTMLButtonElement;
    cycloButton.click();
    fixture.detectChanges();
    expect(cycloButton.getAttribute('aria-pressed')).toBe('true');
    expect(content).not.toContain('Fréquence des contrôles par zone');
    expect(content).not.toContain('Parc dans la période');
    expect(content).not.toContain('Conducteurs dans la période');
    expect(
      (fixture.nativeElement.querySelector('input[formControlName="from"]') as HTMLInputElement)
        .value,
    ).toBe(today);
    expect(
      (fixture.nativeElement.querySelector('input[formControlName="to"]') as HTMLInputElement)
        .value,
    ).toBe(today);
    expect(
      (
        fixture.nativeElement.querySelector(
          'input[formControlName="threshold"]',
        ) as HTMLInputElement
      ).value,
    ).toBe('');
    expect((fixture.nativeElement.querySelector('#proposed-quota') as HTMLInputElement).value).toBe(
      '',
    );
    expect(content).not.toContain('0 / 200');
    expect(content).not.toContain('Alerte indicative');
    expect(content).not.toContain('Les créneaux horaires décrivent');
    expect(content).not.toContain('Observations partielles');
    expect(content).not.toContain('Comptages de trafic');

    const thresholdInput = fixture.nativeElement.querySelector(
      'input[formControlName="threshold"]',
    ) as HTMLInputElement;
    thresholdInput.value = '200';
    thresholdInput.dispatchEvent(new Event('input'));
    (fixture.nativeElement.querySelector('.analytics-filters') as HTMLFormElement).dispatchEvent(
      new Event('submit'),
    );
    fixture.detectChanges();

    expect(fixture.nativeElement.textContent).toContain('Concentration élevée à vérifier');
    expect(fixture.nativeElement.textContent).toContain('75 %');
    expect(fixture.nativeElement.textContent).toContain('150 / 200 contrôles');
  });

  it('keeps the road map visible when the selected period has no observations', async () => {
    api.getHeatmap.mockReturnValue(
      of({
        period,
        limitations: [],
        source: 'inspections',
        features: { type: 'FeatureCollection', features: [] },
      }),
    );
    (fixture.nativeElement.querySelector('.analytics-filters') as HTMLFormElement).dispatchEvent(
      new Event('submit'),
    );

    await vi.waitFor(() => {
      fixture.detectChanges();
      expect(fixture.nativeElement.textContent).toContain(
        'Les rues restent affichées sans intensité.',
      );
      expect(fixture.nativeElement.querySelector('.mobility-map__road')).not.toBeNull();
    });
    expect(fixture.nativeElement.querySelector('.mobility-map__point')).toBeNull();
  });

  it('applies zone, threshold, quota simulation and AI interpretation', () => {
    api.getOverview.mockClear();
    api.getDrivers.mockClear();
    api.getInspectionFrequency.mockClear();
    api.getHeatmap.mockClear();

    const zoneInput = fixture.nativeElement.querySelector(
      'input[formControlName="zone"]',
    ) as HTMLInputElement;
    zoneInput.value = ' centre ';
    zoneInput.dispatchEvent(new Event('input'));

    const thresholdInput = fixture.nativeElement.querySelector(
      'input[formControlName="threshold"]',
    ) as HTMLInputElement;
    thresholdInput.value = '120';
    thresholdInput.dispatchEvent(new Event('input'));

    const filters = fixture.nativeElement.querySelector('.analytics-filters') as HTMLFormElement;
    filters.dispatchEvent(new Event('submit'));
    fixture.detectChanges();

    expect(api.getOverview).toHaveBeenCalledWith(period, 'centre');
    expect(api.getDrivers).toHaveBeenCalledWith(period, 'centre');
    expect(api.getInspectionFrequency).toHaveBeenCalledWith(period, 'centre');
    expect(api.getHeatmap).toHaveBeenCalledWith(period, 'inspections', 'centre');
    expect(api.getMobilityPulse).toHaveBeenCalledWith(period, {
      granularity: 'day',
      category: undefined,
      result: undefined,
      zone: 'centre',
    });
    expect(fixture.nativeElement.textContent).toContain('Seuil indicatif atteint ou dépassé');

    const quotaInput = fixture.nativeElement.querySelector('#proposed-quota') as HTMLInputElement;
    quotaInput.value = '20';
    quotaInput.dispatchEvent(new Event('input'));
    const quotaForm = fixture.nativeElement.querySelector('.quota-form') as HTMLFormElement;
    quotaForm.dispatchEvent(new Event('submit'));
    fixture.detectChanges();

    expect(api.simulateQuota).toHaveBeenCalledWith(20, 'centre');
    expect(fixture.nativeElement.textContent).toContain('Écart : 3');

    const aiBtn = fixture.nativeElement.querySelector('.btn-secondary') as HTMLButtonElement;
    aiBtn.click();
    fixture.detectChanges();

    expect(api.interpretMobility).toHaveBeenCalledWith(period, 'centre');
    expect(api.interpretQuota).toHaveBeenCalledWith(20, 'centre', period);
    expect(fixture.nativeElement.textContent).toContain('MobiPulse');
    expect(fixture.nativeElement.textContent).toContain('MobiAdvisor');
  });

  it('keeps deterministic analysis usable when AI service returns 503', () => {
    api.interpretMobility.mockReturnValue(throwError(() => new HttpErrorResponse({ status: 503 })));
    api.interpretQuota.mockReturnValue(throwError(() => new HttpErrorResponse({ status: 503 })));

    const aiBtn = fixture.nativeElement.querySelector('.btn-secondary') as HTMLButtonElement;
    aiBtn.click();
    fixture.detectChanges();

    expect(fixture.nativeElement.textContent).toContain('Service IA indisponible');
    expect(fixture.nativeElement.textContent).not.toContain('Concentration élevée à vérifier');
    expect(api.interpretQuota).not.toHaveBeenCalled();
  });

  it('exports loaded analytics as CSV and neutralizes formula-like zone values', async () => {
    const zoneInput = fixture.nativeElement.querySelector(
      'input[formControlName="zone"]',
    ) as HTMLInputElement;
    zoneInput.value = '=2+2';
    zoneInput.dispatchEvent(new Event('input'));
    (fixture.nativeElement.querySelector('.analytics-filters') as HTMLFormElement).dispatchEvent(
      new Event('submit'),
    );
    fixture.detectChanges();

    const createObjectURL = vi.fn().mockReturnValue('blob:analytics');
    const revokeObjectURL = vi.fn();
    vi.stubGlobal('URL', { createObjectURL, revokeObjectURL });
    const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});
    (fixture.nativeElement.querySelector('.export-button') as HTMLButtonElement).click();

    expect(clickSpy).toHaveBeenCalledOnce();
    expect(createObjectURL).toHaveBeenCalledOnce();
    const blob = createObjectURL.mock.calls[0][0] as Blob;
    const bytes = new Uint8Array(await blob.arrayBuffer());
    const csv = await blob.text();
    expect(Array.from(bytes.slice(0, 3))).toEqual([0xef, 0xbb, 0xbf]);
    expect(csv).toContain('"Indicateur";"Valeur";"Unité"');
    expect(csv).toContain("'=2+2");
    expect(csv).toContain('"Point heatmap";130;"observations";-18.15;49.4');
    await new Promise((resolve) => window.setTimeout(resolve, 0));
    expect(revokeObjectURL).toHaveBeenCalledWith('blob:analytics');
    clickSpy.mockRestore();
    vi.unstubAllGlobals();
  });
});
