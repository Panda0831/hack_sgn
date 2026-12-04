import { ComponentFixture, TestBed } from '@angular/core/testing';
import { of } from 'rxjs';
import { vi } from 'vitest';
import { AnalyticsApiService } from '../../../core/analytics/analytics-api.service';
import { AnalyticsPanels } from './analytics-panels';

describe('AnalyticsPanels', () => {
  const period = { from: '2026-12-01', to: '2026-12-04' };
  let api: {
    getOverview: ReturnType<typeof vi.fn>;
    getTraffic: ReturnType<typeof vi.fn>;
    getHeatmap: ReturnType<typeof vi.fn>;
    simulateQuota: ReturnType<typeof vi.fn>;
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
      getTraffic: vi.fn().mockReturnValue(
        of({
          period,
          limitations: [],
          observations: 1,
          tuk_count: 12,
          cyclo_count: 8,
          observed_minutes: 5,
        }),
      ),
      getHeatmap: vi.fn().mockReturnValue(
        of({
          period,
          limitations: [],
          source: 'traffic_counts',
          features: {
            type: 'FeatureCollection',
            features: [
              {
                type: 'Feature',
                geometry: { type: 'Point', coordinates: [49.4, -18.15] },
                properties: { count: 20 },
              },
            ],
          },
        }),
      ),
      simulateQuota: vi.fn().mockReturnValue(
        of({
          current_active: 12,
          proposed_quota: 15,
          difference: 3,
          limitations: ['Scénario arithmétique, pas une recommandation automatique.'],
        }),
      ),
    };

    await TestBed.configureTestingModule({
      imports: [AnalyticsPanels],
      providers: [{ provide: AnalyticsApiService, useValue: api }],
    }).compileComponents();

    fixture = TestBed.createComponent(AnalyticsPanels);
    fixture.detectChanges();
  });

  it('loads analytics panels and renders returned heatmap points', () => {
    expect(api.getOverview).toHaveBeenCalledWith(period, undefined);
    expect(api.getTraffic).toHaveBeenCalledWith(period, undefined);
    expect(api.getHeatmap).toHaveBeenCalledWith(period, 'traffic_counts');

    const content = fixture.nativeElement.textContent as string;
    const zoneCard = fixture.nativeElement.querySelector('.zone-analysis-card') as HTMLElement;
    expect(content).toContain('12 véhicules actifs');
    expect(content).toContain('Points de heatmap');
    expect(content).toContain('20 observations');
    expect(content).toContain('49.4000° long.');
    expect(zoneCard.querySelector('#analytics-panels-title')?.textContent).toContain(
      'Analyse par zone',
    );
    expect(zoneCard.querySelector('.analytics-filters')).toBeTruthy();
    expect(zoneCard.querySelector('.zone-map[aria-hidden="true"]')).toBeTruthy();
    expect(zoneCard.querySelector('.zone-map__trace[pathLength="100"]')).toBeTruthy();
  });

  it('applies the selected zone and heatmap source, then simulates a quota', () => {
    api.getOverview.mockClear();
    api.getTraffic.mockClear();
    api.getHeatmap.mockClear();

    const zoneInput = fixture.nativeElement.querySelector(
      'input[formControlName="zone"]',
    ) as HTMLInputElement;
    zoneInput.value = ' centre ';
    zoneInput.dispatchEvent(new Event('input'));

    const sourceSelect = fixture.nativeElement.querySelector(
      'select[formControlName="source"]',
    ) as HTMLSelectElement;
    sourceSelect.value = 'inspections';
    sourceSelect.dispatchEvent(new Event('change'));

    const filters = fixture.nativeElement.querySelector('.analytics-filters') as HTMLFormElement;
    filters.dispatchEvent(new Event('submit'));
    fixture.detectChanges();

    expect(api.getOverview).toHaveBeenCalledWith(period, 'centre');
    expect(api.getTraffic).toHaveBeenCalledWith(period, 'centre');
    expect(api.getHeatmap).toHaveBeenCalledWith(period, 'inspections');

    const quotaInput = fixture.nativeElement.querySelector('#proposed-quota') as HTMLInputElement;
    quotaInput.value = '20';
    quotaInput.dispatchEvent(new Event('input'));
    const quotaForm = fixture.nativeElement.querySelector('.quota-form') as HTMLFormElement;
    quotaForm.dispatchEvent(new Event('submit'));
    fixture.detectChanges();

    expect(api.simulateQuota).toHaveBeenCalledWith(20);
    expect(fixture.nativeElement.textContent).toContain('Écart : 3');
  });
});
