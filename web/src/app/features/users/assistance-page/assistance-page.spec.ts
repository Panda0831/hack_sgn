import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { of } from 'rxjs';
import { vi } from 'vitest';
import { AiApiService, AgentRun } from '../../../core/admin/ai-api.service';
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
});
