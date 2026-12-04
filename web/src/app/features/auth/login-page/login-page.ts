import { Component, inject, signal } from '@angular/core';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';
import { finalize } from 'rxjs';
import { AuthApiService } from '../../../core/auth/auth-api.service';
import { authErrorMessage, authFieldError } from '../../../core/auth/auth-error';
import { AuthShell } from '../components/auth-shell/auth-shell';

@Component({
  selector: 'app-login-page',
  imports: [AuthShell, ReactiveFormsModule, RouterLink],
  templateUrl: './login-page.html',
  styleUrl: './login-page.css',
})
export class LoginPage {
  private readonly authApi = inject(AuthApiService);
  private readonly router = inject(Router);

  protected readonly form = new FormGroup({
    email: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.email],
    }),
    password: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required],
    }),
  });
  protected readonly pending = signal(false);
  protected readonly passwordVisible = signal(false);
  protected readonly errorMessage = signal<string | null>(null);
  protected readonly emailServerError = signal<string | null>(null);
  protected readonly successMessage = signal<string | null>(null);

  protected togglePasswordVisibility(): void {
    this.passwordVisible.update((visible) => !visible);
  }

  protected submit(): void {
    this.form.markAllAsTouched();
    this.errorMessage.set(null);
    this.emailServerError.set(null);
    this.successMessage.set(null);
    if (this.form.invalid || this.pending()) {
      return;
    }

    this.pending.set(true);
    this.authApi
      .authenticateMunicipalWorkspace(this.form.getRawValue())
      .pipe(finalize(() => this.pending.set(false)))
      .subscribe({
        next: () => void this.router.navigate(['/dashboard']),
        error: (error: unknown) => {
          this.errorMessage.set(authErrorMessage(error, 'login'));
          this.emailServerError.set(authFieldError(error, 'email'));
        },
      });
  }

  protected emailError(): string | null {
    const control = this.form.controls.email;
    if (control.touched && control.hasError('required')) {
      return 'Saisissez votre adresse e-mail.';
    }
    if (control.touched && control.hasError('email')) {
      return 'Saisissez une adresse e-mail valide.';
    }
    return this.emailServerError();
  }

  protected passwordError(): string | null {
    const control = this.form.controls.password;
    return control.touched && control.hasError('required')
      ? 'Saisissez votre mot de passe.'
      : null;
  }
}
