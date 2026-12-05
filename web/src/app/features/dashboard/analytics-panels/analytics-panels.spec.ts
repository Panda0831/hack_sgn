import { HttpErrorResponse } from '@angular/common/http';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { of, throwError } from 'rxjs';
import { vi } from 'vitest';
import { AnalyticsApiService } from '../../../core/analytics/analytics-api.service';
import { AnalyticsPanels } from './analytics-panels';

describe('AnalyticsPanels', () => {
  const period = { from: '2026-12-01', to: '2026-12-04' };
  let api: {
    getOverview: ReturnType<typeof vi.fn>;
    getDrivers: ReturnType<typeof vi.fn>;
    getTraffic: ReturnType<typeof vi.fn>;
    getHeatmap: ReturnType<typeof vi.fn>;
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
      getTraffic: vi.fn().mockReturnValue(
        of({
          period,
          limitations: [],
          observations: 1,
          legacy_observations: 1,
          tuk_count: 90,
          cyclo_count: 60,
          observed_minutes: 15,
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
                geometry: { type: 'Point', coordinates: [49.41, -18.16] },
                properties: { count: 20, tuk_tuk: 12, cyclo_pousse: 6, unknown: 2 },
              },
              {
                type: 'Feature',
                geometry: { type: 'Point', coordinates: [49.4, -18.15] },
                properties: { count: 130, tuk_tuk: 80, cyclo_pousse: 45, unknown: 5 },
              },
            ],
          },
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
      providers: [provideRouter([]), { provide: AnalyticsApiService, useValue: api }],
    }).compileComponents();

    fixture = TestBed.createComponent(AnalyticsPanels);
    fixture.detectChanges();
  });

  it('loads analytics panels, highlights the main hotspot and warns at 75% threshold', () => {
    expect(api.getOverview).toHaveBeenCalledWith(period, undefined);
    expect(api.getDrivers).toHaveBeenCalledWith(period, undefined);
    expect(api.getTraffic).toHaveBeenCalledWith(period, undefined);
    expect(api.getHeatmap).toHaveBeenCalledWith(period, 'traffic_counts', undefined);

    const content = fixture.nativeElement.textContent as string;
    const zoneCard = fixture.nativeElement.querySelector('.zone-analysis-card') as HTMLElement;
    expect(content).toContain('12 véhicules actifs');
    expect(content).toContain('9 conducteurs actifs · 7 affectés');
    expect(content).toContain('Points de heatmap');
    expect(content).toContain('130 observations');
    expect(content).toContain('49.4000° long.');
    expect(zoneCard.querySelector('#analytics-panels-title')?.textContent).toContain('Mobilité & IA');
    expect(zoneCard.querySelector('.analytics-filters')).toBeTruthy();
    expect(zoneCard.textContent).toContain('Données d’observation réelles uniquement');
    expect(fixture.nativeElement.querySelector('.analytics-tabs')).toBeTruthy();
    expect(fixture.nativeElement.querySelector('a[href="/mobilite-ia/carte"]')).toBeTruthy();
    expect(content).toContain('Point chaud principal');
    expect(content).toContain('Concentration élevée à vérifier');
    expect(content).toContain('75 %');
    expect(content).toContain('150 / 200 passages');
  });

  it('applies zone, threshold, heatmap source, quota simulation and AI interpretation', () => {
    api.getOverview.mockClear();
    api.getDrivers.mockClear();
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
    expect(api.getTraffic).toHaveBeenCalledWith(period, 'centre');
    expect(api.getHeatmap).toHaveBeenCalledWith(period, 'inspections', 'centre');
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
    expect(api.interpretQuota).toHaveBeenCalledWith(20, 'centre');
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
    expect(fixture.nativeElement.textContent).toContain('Concentration élevée à vérifier');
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
