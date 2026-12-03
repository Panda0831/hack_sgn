import {Component, OnInit, signal} from '@angular/core';
import {bootstrapApplication} from '@angular/platform-browser';

@Component({
  selector: 'app-root',
  template: `<main><h1>Mobi’501</h1><p role="status">{{ status() }}</p>
    <button (click)="check()" [disabled]="loading()">Vérifier la connexion</button></main>`,
  styles: [`:host {font: 1.1rem system-ui, sans-serif; color: #173846}
    main {max-width: 36rem; margin: 12vh auto; padding: 1.5rem}
    button {padding: .6rem 1rem; font: inherit}`]
})
class App implements OnInit {
  readonly status = signal('Vérification de la connexion…');
  readonly loading = signal(false);

  ngOnInit() { void this.check(); }

  async check() {
    this.loading.set(true);
    try {
      const response = await fetch('/api/v1/health/', {cache: 'no-store'});
      const health = await response.json();
      this.status.set(response.ok && health.database === 'ok'
        ? 'API et base géographique disponibles.' : 'Service indisponible.');
    } catch {
      this.status.set('Connexion au service impossible.');
    } finally {
      this.loading.set(false);
    }
  }
}

bootstrapApplication(App).catch(console.error);
