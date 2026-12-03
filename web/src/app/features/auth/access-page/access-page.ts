import { Component } from '@angular/core';
import { RouterLink } from '@angular/router';
import { AuthShell } from '../components/auth-shell/auth-shell';

@Component({
  selector: 'app-access-page',
  imports: [AuthShell, RouterLink],
  templateUrl: './access-page.html',
  styleUrl: './access-page.css',
})
export class AccessPage {}
