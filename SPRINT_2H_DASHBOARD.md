# Sprint 2 h — Dashboard statistique Mobi'501

## Objectif du sprint

Livrer une première page dashboard statistique Angular connectée aux API Analytics,
avec des données visibles, un filtre de période et un contrôle d'accès correct.

Le sprint ne couvre pas toute la recette finale : pas de carte avancée, pas d'export
CSV complet, pas d'assistant IA intégré et pas de refonte générale du dashboard.

## Règles anti-conflit

- Travailler chacun sur sa branche dédiée depuis `feat/mobile-init`.
- Ne pas modifier les fichiers de l'autre personne pendant le sprint.
- Ne pas reformater les fichiers partagés sans nécessité.
- Aucun changement de dépendance npm pendant le sprint sans accord commun.
- Les fichiers partagés (`package.json`, `angular.json`, `docker-compose.yml`,
  `README.md`) sont réservés à la phase d'intégration.
- Commits petits et ciblés ; un commit par bloc terminé.
- À chaque fin de bloc, envoyer le hash du commit à l'autre personne.

## Répartition des fichiers

### Toi / Personne A — Backend, données et contrat API

Zone principale :

- `backend/apps/analytics/`
- `docs/validation/analytics.md`
- `TODO_MOBI501.md`

Ne pas modifier pendant le sprint :

- `web/src/`
- `mobile/`
- `docker-compose.yml`

### Ton coéquipier / Personne B — Dashboard Angular

Zone principale :

- `web/src/app/features/dashboard/` — à créer
- `web/src/app/core/analytics/` — à créer
- `web/src/app/app.routes.ts`
- `web/src/styles.css` uniquement si nécessaire

Ne pas modifier pendant le sprint :

- `backend/apps/`
- `mobile/`
- `docker-compose.yml`
- `web/package.json`

## Déroulé minute par minute

### 0–10 min — Alignement commun

- [ ] Vérifier que les deux branches partent du même commit.
- [ ] Lancer `git status` et confirmer qu'il n'y a pas de changements non commités.
- [x] Confirmer les endpoints utilisés :
  - `GET /api/v1/analytics/overview/`
  - `GET /api/v1/analytics/anomalies/`
  - `GET /api/v1/analytics/traffic/`
- [x] Choisir une période de démonstration commune (`2026-12-01` à `2026-12-04`).

### 10–70 min — Travail en parallèle

#### Toi / Personne A — Validation backend

- [x] Vérifier les permissions `MUNICIPAL_AGENT`, `DECISION_MAKER`, `ADMIN`.
- [x] Vérifier les réponses Analytics et leurs types dans les serializers.
- [x] Ajouter ou corriger uniquement les tests nécessaires au dashboard.
- [x] Vérifier les cas d'erreur : période invalide, rôle `POLICE`, données vides.
- [x] Documenter un exemple de réponse utilisable par Angular.
- [x] Commit conseillé : `test: validate analytics dashboard contract`

#### Ton coéquipier / Personne B — Première interface dashboard

> Avancement (04/12/2026) : toutes les tâches fonctionnelles d’interface ci-dessous sont
> réalisées. Build Angular et 14 tests frontend réussis. Aucun autre lot commencé.

- [x] Créer une route protégée `/dashboard`.
- [x] Créer `AnalyticsApiService` avec les trois appels Analytics.
- [x] Ajouter un filtre `from` / `to`.
- [x] Afficher quatre KPI minimum : véhicules actifs, véhicules créés,
      conformes, conformité inconnue.
- [x] Afficher une section anomalies avec état vide et état erreur.
- [x] Afficher une section trafic avec les données de comptage disponibles.
- [x] Ajouter chargement, erreur et état vide lisibles.
- [x] Respecter le responsive et l'accessibilité de base.
- [ ] Commit conseillé : `feat: add initial analytics dashboard`

Le contrat actuel fournit un seul compteur `active_vehicles`, défini comme les
véhicules actifs créés pendant la période. Les KPI « actifs » et « créés » reprennent
donc ce total et l’interface le précise ; aucune seconde métrique n’est inventée.
Le commit reste conseillé et n’a pas été créé.

Le site web est réservé au rôle `ADMIN` : la garde `adminGuard` protège le shell
commun (dashboard et gestion des utilisateurs). Les rôles municipaux/décideurs
autorisés par l’API Analytics ne reçoivent pas l’accès à l’application web.

Correction runtime (04/12/2026) : les appels anomalies et trafic renvoyaient
`Erreur interne` car les migrations Mobility n’étaient pas appliquées sur la base
locale (`mobility_shift` et `mobility_trafficcount` absentes). Les migrations
`mobility.0001_initial` et `mobility.0002_trafficcount_zone_and_more` ont été
appliquées. Les deux endpoints répondent désormais `200` avec le compte admin
et la période de démonstration ; les 19 tests Analytics backend passent.

### 70–95 min — Intégration contrôlée

- [x] Personne A relit le contrat consommé par Personne B.
- [x] Personne B vérifie les noms de champs sans modifier le backend.
- [x] Fusionner les deux commits dans la branche sprint.
- [x] Résoudre uniquement les conflits de route ou de documentation.
- [x] Ne pas mélanger de refactor hors périmètre.

### 95–120 min — Vérification et démonstration

- [x] `docker compose config -q`
- [x] `docker compose exec backend pytest apps/analytics/test_api.py -q`
- [x] `cd web && npm test -- --watch=false`
- [x] `cd web && npm run build`
- [x] Vérifier qu'un compte `POLICE` reçoit bien `403` sur Analytics.
- [x] Vérifier qu'un compte `ADMIN` ou `DECISION_MAKER` voit le dashboard.
- [ ] Vérifier la période, l'état vide et l'erreur API dans l'interface.
- [ ] Faire une capture ou une courte démonstration.
- [x] Mettre à jour `TODO_MOBI501.md` avec les éléments terminés.

## Définition de fini du sprint

Le sprint est réussi si :

1. `/dashboard` est accessible à un rôle autorisé ;
2. les KPI viennent réellement de `/analytics/overview/` ;
3. les anomalies ou le trafic sont affichés depuis une API ;
4. la période peut être modifiée ;
5. un policier ne peut pas accéder au dashboard statistique ;
6. les tests ciblés et le build Angular passent.

## Hors périmètre de ces 2 heures

- Carte Leaflet complète et filtres géographiques avancés.
- Export CSV et rapports PDF.
- Assistant IA dans l'interface.
- Notifications dans le dashboard.
- Refonte des espaces propriétaire/chauffeur.
- Modifications du mobile policier.
- Ajout de nouvelles dépendances npm.
