import { HttpErrorResponse } from '@angular/common/http';
import { Component, inject, signal } from '@angular/core';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { finalize, forkJoin } from 'rxjs';
import { AiApiService, AgentRun } from '../../../core/admin/ai-api.service';
import { RegistryApiService } from '../../../core/admin/registry-api.service';
import { DriverProfile, Vehicle } from '../../../core/admin/registry-api.models';

@Component({
  selector: 'app-assistance-page',
  imports: [ReactiveFormsModule, RouterLink],
  templateUrl: './assistance-page.html',
  styleUrl: './assistance-page.css',
})
export class AssistancePage {
  private readonly api = inject(AiApiService);
  private readonly registryApi = inject(RegistryApiService);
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
  protected readonly verifyForm = new FormGroup({
    entityType: new FormControl<'DRIVER' | 'VEHICLE'>('DRIVER', { nonNullable: true }),
    entityId: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required],
    }),
  });
  protected readonly runs = signal<AgentRun[]>([]);
  protected readonly drivers = signal<DriverProfile[]>([]);
  protected readonly vehicles = signal<Vehicle[]>([]);
  protected readonly current = signal<AgentRun | null>(null);
  protected readonly loading = signal(true);
  protected readonly profilesLoading = signal(true);
  protected readonly pending = signal(false);
  protected readonly error = signal<string | null>(null);
  protected readonly profilesError = signal<string | null>(null);

  constructor() {
    this.loadHistory();
    this.loadProfiles();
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
    this.run(this.api.chat(question), true);
  }

  protected advise(): void {
    this.adviceForm.markAllAsTouched();
    if (this.adviceForm.invalid || this.pending()) return;
    this.run(this.api.advice(this.adviceForm.controls.quota.value));
  }

  protected changeVerifyType(): void {
    this.verifyForm.controls.entityId.reset('');
  }

  protected verifyDossier(): void {
    this.verifyForm.markAllAsTouched();
    if (this.verifyForm.invalid || this.pending()) return;
    this.run(
      this.api.verifyDossier(
        this.verifyForm.controls.entityType.value,
        this.verifyForm.controls.entityId.value,
      ),
      false,
    );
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

  private run(request: ReturnType<AiApiService['chat']>, clearChat = true): void {
    this.pending.set(true);
    this.error.set(null);
    request.pipe(finalize(() => this.pending.set(false))).subscribe({
      next: (run) => {
        this.current.set(run);
        if (clearChat) this.chatForm.reset({ question: '' });
        this.loadHistory();
      },
      error: (error: unknown) =>
        this.error.set(this.analysisError(error)),
    });
  }

  private analysisError(error: unknown): string {
    if (error instanceof HttpErrorResponse && error.status === 401) {
      return 'Votre session a expiré. Reconnectez-vous, puis relancez l’analyse.';
    }
    if (error instanceof HttpErrorResponse && error.status === 403) {
      return 'Votre compte ne dispose pas des droits nécessaires pour cette analyse.';
    }
    if (error instanceof HttpErrorResponse && error.status === 503) {
      const body: unknown = error.error;
      if (typeof body === 'object' && body !== null) {
        const message = (body as Record<string, unknown>)['message'];
        if (typeof message === 'string') {
          return `${message} Aucun résultat n’a été enregistré.`;
        }
      }
    }
    return 'L’analyse IA est indisponible. Aucun résultat n’a été enregistré.';
  }

  private loadProfiles(): void {
    forkJoin({
      drivers: this.registryApi.drivers(),
      vehicles: this.registryApi.vehicles(),
    })
      .pipe(finalize(() => this.profilesLoading.set(false)))
      .subscribe({
        next: ({ drivers, vehicles }) => {
          this.drivers.set(drivers);
          this.vehicles.set(vehicles);
        },
        error: () => this.profilesError.set('Impossible de charger les chauffeurs et véhicules.'),
      });
  }
}
