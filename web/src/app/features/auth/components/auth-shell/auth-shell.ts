import { Component } from '@angular/core';
import { RouterLink } from '@angular/router';
import { TukTukIllustration } from '../../../../shared/components/tuktuk-illustration/tuktuk-illustration';

@Component({
  selector: 'app-auth-shell',
  imports: [RouterLink, TukTukIllustration],
  templateUrl: './auth-shell.html',
  styleUrl: './auth-shell.css',
})
export class AuthShell {}
