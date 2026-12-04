import { HttpErrorResponse } from '@angular/common/http';
import { Component, inject, signal } from '@angular/core';
import { ActivatedRoute } from '@angular/router';
import { finalize } from 'rxjs';
import { PublicQRVerification } from '../../core/admin/registry-api.models';
import { RegistryApiService } from '../../core/admin/registry-api.service';

@Component({
  selector: 'app-public-qr-page',
  templateUrl: './public-qr-page.html',
  styleUrl: './public-qr-page.css',
})
export class PublicQrPage {
  private readonly route = inject(ActivatedRoute);
  private readonly api = inject(RegistryApiService);

  protected readonly loading = signal(true);
  protected readonly error = signal(false);
  protected readonly result = signal<PublicQRVerification | null>(null);

  constructor() {
    this.route.paramMap.subscribe((params) => {
      const type = params.get('type');
      const token = params.get('token');
      this.result.set(null);
      this.error.set(false);
      if ((type !== 'driver' && type !== 'vehicle') || !token) {
        this.loading.set(false);
        this.error.set(true);
        return;
      }

      this.loading.set(true);
      this.api
        .verifyPublicQr(type, token)
        .pipe(finalize(() => this.loading.set(false)))
        .subscribe({
          next: (result) => this.result.set(result),
          error: (err: unknown) => {
            this.error.set(true);
            if (err instanceof HttpErrorResponse && err.status === 404) {
              this.result.set(null);
            }
          },
        });
    });
  }

  protected statusLabel(status: PublicQRVerification['status']): string {
    return {
      VALID: 'Identité vérifiée',
      REVOKED: 'QR révoqué',
      INACTIVE: 'Dossier inactif',
      INVALID: 'QR non reconnu',
    }[status];
  }

  protected typeLabel(type: PublicQRVerification['subject_type']): string {
    return type === 'DRIVER' ? 'Chauffeur enregistré' : 'Véhicule enregistré';
  }

  protected vehicleLabel(type: PublicQRVerification['vehicle_type']): string {
    return type === 'CYCLO_POUSSE' ? 'Cyclo-pousse' : 'Tuk-tuk';
  }
}
