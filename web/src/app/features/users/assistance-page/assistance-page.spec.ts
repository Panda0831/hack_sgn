import { ComponentFixture, TestBed } from '@angular/core/testing';
import { HttpErrorResponse } from '@angular/common/http';
import { provideRouter } from '@angular/router';
import { of, throwError } from 'rxjs';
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
  const chat = vi.fn(() => of(run));
  const aiApi = {
    history: vi.fn(() => of({ count: 1, next: null, previous: null, results: [run] })),
    verifyDossier,
    chat,
    advice: vi.fn(() => of(run)),
  };
  let fixture: ComponentFixture<AssistancePage>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [AssistancePage],
      providers: [
        provideRouter([]),
        {
          provide: AiApiService,
          useValue: aiApi,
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

  it('shows the safe provider diagnosis when an AI request fails', () => {
    chat.mockReturnValueOnce(
      throwError(
        () =>
          new HttpErrorResponse({
            status: 503,
            error: {
              code: 'GEMINI_AUTHENTICATION',
              message: 'Google refuse la clé Gemini.',
              details: {},
            },
          }),
      ),
    );
    const form = (fixture.nativeElement as HTMLElement).querySelector('form');
    const textarea = form?.querySelector('textarea');
    if (!form || !textarea) throw new Error('Chat form was not rendered');
    textarea.value = 'Question de test';
    textarea.dispatchEvent(new Event('input'));
    fixture.detectChanges();
    form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
    fixture.detectChanges();

    expect(fixture.nativeElement.textContent).toContain(
      'Google refuse la clé Gemini. Aucun résultat n’a été enregistré.',
    );
  });

  it('asks the user to sign in again when the AI API returns 401', () => {
    chat.mockReturnValueOnce(
      throwError(
        () =>
          new HttpErrorResponse({
            status: 401,
            error: { code: 'AUTHENTICATION_ERROR' },
          }),
      ),
    );
    const form = (fixture.nativeElement as HTMLElement).querySelector('form');
    const textarea = form?.querySelector('textarea');
    if (!form || !textarea) throw new Error('Chat form was not rendered');
    textarea.value = 'Question de test';
    textarea.dispatchEvent(new Event('input'));
    fixture.detectChanges();
    form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
    fixture.detectChanges();

    expect(fixture.nativeElement.textContent).toContain(
      'Votre session a expiré. Reconnectez-vous, puis relancez l’analyse.',
    );
  });
});
