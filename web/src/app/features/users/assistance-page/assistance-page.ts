import { Component, inject, signal } from '@angular/core';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { finalize } from 'rxjs';
import { AiApiService, AgentRun } from '../../../core/admin/ai-api.service';

@Component({
  selector: 'app-assistance-page',
  imports: [ReactiveFormsModule, RouterLink],
  templateUrl: './assistance-page.html',
  styleUrl: './assistance-page.css',
})
export class AssistancePage {
  private readonly api = inject(AiApiService);
  protected readonly chatForm = new FormGroup({
    question: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.maxLength(2000)],
    }),
  });
  protected readonly adviceForm = new FormGroup({
    quota: new FormControl(15, {
      nonNullable: true,
      validators: [Validators.required, Validators.min(0)],
    }),
  });
  protected readonly runs = signal<AgentRun[]>([]);
  protected readonly current = signal<AgentRun | null>(null);
  protected readonly loading = signal(true);
  protected readonly pending = signal(false);
  protected readonly error = signal<string | null>(null);

  constructor() {
    this.loadHistory();
  }

  protected loadHistory(): void {
    this.loading.set(true);
    this.api
      .history()
      .pipe(finalize(() => this.loading.set(false)))
      .subscribe({
        next: (page) => this.runs.set(page.results),
        error: () => this.error.set('Impossible de charger l’historique des analyses.'),
      });
  }

  protected ask(): void {
    this.chatForm.markAllAsTouched();
    if (this.chatForm.invalid || this.pending()) return;
    const question = this.chatForm.controls.question.value.trim();
    this.run(this.api.chat(question));
  }

  protected advise(): void {
    this.adviceForm.markAllAsTouched();
    if (this.adviceForm.invalid || this.pending()) return;
    this.run(this.api.advice(this.adviceForm.controls.quota.value));
  }

  protected date(value: string): string {
    return new Intl.DateTimeFormat('fr-FR', { dateStyle: 'medium', timeStyle: 'short' }).format(
      new Date(value),
    );
  }

  protected sourceLabel(source: unknown): string {
    if (typeof source === 'string') return source;
    try {
      return JSON.stringify(source) ?? 'Source non détaillée';
    } catch {
      return 'Source non détaillée';
    }
  }

  private run(request: ReturnType<AiApiService['chat']>): void {
    this.pending.set(true);
    this.error.set(null);
    request.pipe(finalize(() => this.pending.set(false))).subscribe({
      next: (run) => {
        this.current.set(run);
        this.chatForm.reset({ question: '' });
        this.loadHistory();
      },
      error: () =>
        this.error.set('L’analyse IA est indisponible. Aucun résultat n’a été enregistré.'),
    });
  }
}
