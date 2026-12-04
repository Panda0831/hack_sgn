# Sprint 1 h — 3 personnes (Analyse, Socle, Refonte Dashboard)

## Objectif du sprint

Faire avancer en parallèle trois chantiers indépendants sur 1 heure sans conflit Git :

1. **Analyse** : exposer `zone`, `heatmap` et `simulation` côté service/panneaux Angular.
2. **Socle** : connecter `sync/pull/`, `qr/verify/` et GPS sur mobile + peupler un jeu de démo en base.
3. **Refonte Dashboard** : moderniser la navigation et la mise en page du dashboard Angular.

## Règles anti-conflit

- Les trois personnes créent leur branche depuis le même commit commun sur `feature/frontWeb`.
- Chaque personne reste strictement dans sa zone de fichiers pendant les 45 premières minutes.
- Aucun ajout de dépendance `npm` ou `pip` sans accord commun.
- Ne pas modifier `backend/apps/analytics/` ni `web/angular.json`.
- Commits petits et ciblés ; partager le hash à la fin du bloc d'implémentation.

## Répartition des fichiers

### Personne 1 — Côté Analyse

Zone exclusive :

- `web/src/app/core/analytics/analytics.models.ts`
- `web/src/app/core/analytics/analytics-api.service.ts`
- `web/src/app/core/analytics/analytics-api.service.spec.ts`
- `web/src/app/features/dashboard/analytics-panels/` (à créer)
- `docs/validation/analytics.md`

Ne pas modifier :

- `web/src/app/features/dashboard/dashboard-page/`
- `web/src/app/features/users/components/user-shell/`
- `mobile/`
- `backend/apps/`

### Personne 2 — Le Socle (Base, registre, QR, mobile)

Zone exclusive :

- `mobile/App.tsx`
- `mobile/src/controlService.ts`
- `mobile/src/` (nouveaux services `sync` / `verify` / GPS ; éviter de casser `ScanResultScreen.tsx`)
- Données de démonstration en base via API / commande dédiée sans casser les contrats existants

Ne pas modifier :

- `web/`
- `backend/apps/analytics/`

### Personne 3 — Refonte du Dashboard

Zone exclusive :

- `web/src/app/features/dashboard/dashboard-page/`
- `web/src/app/features/users/components/user-shell/`
- `web/src/styles.css`

Ne pas modifier :

- `web/src/app/core/analytics/`
- `web/src/app/features/dashboard/analytics-panels/`
- `mobile/`
- `backend/`

## Déroulé minute par minute

### 0–10 min — Alignement commun

- [ ] Vérifier que les trois branches partent du même commit sur `feature/frontWeb`.
- [ ] Lancer `git status` et confirmer un arbre de travail propre.
- [ ] Vérifier que Docker tourne (`docker compose ps`) et que `http://127.0.0.1:4200` répond.

### 10–45 min — Développement en parallèle

#### Personne 1 — Analyse

- [x] Ajouter le paramètre optionnel `zone` sur `getOverview` et `getTraffic` (sans jamais l'envoyer sur `getAnomalies` ni en chaîne vide).
- [x] Ajouter `getHeatmap(period, source)` (`inspections` | `traffic_counts`) et `simulateQuota(proposedQuota)` dans `AnalyticsApiService`.
- [x] Couvrir les nouveaux appels dans `analytics-api.service.spec.ts`.
- [x] Créer un composant autonome dans `analytics-panels/` (filtre zone + simulateur de quota + points heatmap).
- [x] Documenter `heatmap`, `simulation` et `zone` dans `docs/validation/analytics.md`.
- [ ] Commit conseillé : `feat(analytics): add zone, heatmap and quota simulation panels`

#### Personne 2 — Socle

- [ ] Implémenter la récupération `GET /api/v1/sync/pull/` dans `mobile/` (cache local + clés publiques + révocations).
- [ ] Connecter `POST /api/v1/qr/verify/` et la vérification hors ligne pour alimenter `ScanVerification` dans `ScanResultScreen.tsx`.
- [ ] Capturer ou fournir la position GPS dans `ControlDraft.location` pour `sync/push/`.
- [ ] Peupler des données de démonstration en base (véhicule, chauffeur, document, association, QR signés, comptages trafic).
- [ ] Commit conseillé : `feat(mobile): wire sync pull and qr verify to scan flow`

#### Personne 3 — Refonte Dashboard

- [ ] Nettoyer `user-shell.html` : retirer/masquer les liens factices hors périmètre (`Facturation`, `Projets`, `Communication`) et garder une navigation claire.
- [ ] Refondre `dashboard-page.html` et `dashboard-page.css` : supprimer la carte redondante *Véhicules actifs / créés*, mettre en avant les proportions du parc et améliorer les cartes anomalies/trafic.
- [ ] Prévoir l'emplacement d'intégration pour les panneaux `analytics-panels/`.
- [ ] Vérifier le responsive mobile/tablette et les budgets CSS dans `npm run build`.
- [ ] Mettre à jour `dashboard-page.spec.ts`.
- [ ] Commit conseillé : `style(dashboard): redesign layout and navigation shell`

### 45–60 min — Intégration et vérification

- [ ] Fusionner dans l'ordre : **Analyse** → **Refonte Dashboard** (brancher `analytics-panels` dans `dashboard-page`) → **Socle**.
- [ ] `docker compose exec backend pytest apps/analytics/test_api.py -q`
- [ ] `cd web && npm test -- --watch=false && npm run build`
- [ ] `cd mobile && npm exec tsc -- --noEmit`
- [ ] Reconstruire `frontend` si besoin (`docker compose up -d --build frontend`) et tester sur `http://127.0.0.1:4200/dashboard` avec des données réelles.
- [ ] Mettre à jour `TODO_MOBI501.md`.

## Définition de fini du sprint

Le sprint est réussi si :

1. Le dashboard refondu est lisible, responsive et affiche les KPI, anomalies, trafic, filtre zone et simulation de quota ;
2. L'application mobile consomme le socle (`sync/pull/` et/ou `qr/verify/`) et alimente `ScanResultScreen` ;
3. Des données de démonstration réelles apparaissent sur le web et le mobile ;
4. Les tests ciblés backend, le build Angular et `tsc` mobile passent sans erreur.
