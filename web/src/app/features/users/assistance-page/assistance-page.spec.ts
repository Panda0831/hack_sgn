import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { of } from 'rxjs';
import { vi } from 'vitest';
import { AiApiService, AgentRun } from '../../../core/admin/ai-api.service';
import { RegistryApiService } from '../../../core/admin/registry-api.service';
import { AssistancePage } from './assistance-page';

describe('AssistancePage', () => {
  const run: AgentRun = {
    id: 'run-1',
    agent: 'MobiAssistant',
    status: 'COMPLETED',
    answer: 'Analyse disponible.',
    sources: ['registry:vehicle-1', { type: 'traffic_counts', id: 8 }],
    limitations: ['Aucune extrapolation.'],
    created_at: '2026-12-04T10:00:00Z',
  };
  const verifyDossier = vi.fn(() => of(run));
  let fixture: ComponentFixture<AssistancePage>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [AssistancePage],
      providers: [
        provideRouter([]),
        {
          provide: AiApiService,
          useValue: {
            history: vi.fn(() => of({ count: 1, next: null, previous: null, results: [run] })),
            verifyDossier,
          },
        },
        {
          provide: RegistryApiService,
          useValue: {
            drivers: vi.fn(() =>
              of([
                {
                  id: 'driver-1',
                  first_name: 'Nadia',
                  last_name: 'Test',
                  status: 'PENDING',
                  is_compliant: false,
                  compliance_reasons: [],
                },
              ]),
            ),
            vehicles: vi.fn(() => of([])),
          },
        },
      ],
    }).compileComponents();
    fixture = TestBed.createComponent(AssistancePage);
    fixture.detectChanges();
  });

  it('shows source references and limits in AI history', () => {
    const content = (fixture.nativeElement as HTMLElement).textContent ?? '';
    expect(content).toContain('registry:vehicle-1');
    expect(content).toContain('traffic_counts');
    expect(content).toContain('Aucune extrapolation.');
  });

  it('submits the selected driver dossier to MobiVerify', () => {
    const form = (fixture.nativeElement as HTMLElement).querySelectorAll('form')[2];
    const selects = form.querySelectorAll('select');
    selects[1].value = 'driver-1';
    selects[1].dispatchEvent(new Event('change'));
    fixture.detectChanges();
    form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
    fixture.detectChanges();

    expect(verifyDossier).toHaveBeenCalledWith('DRIVER', 'driver-1');
  });
});
