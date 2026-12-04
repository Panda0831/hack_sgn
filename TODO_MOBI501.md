# TODO Mobi'501 — suivi partagé

Objectif : suivre l'écart entre les API existantes et le cahier des charges final v1.2.

`TODO_PRIORISE.md` est le suivi prioritaire. Cette liste est réalignée avec
l'intégration F14/F15 présente sur `main`; la recette bout en bout reste à faire.

Légende :

- `[x]` présent et couvert par des tests backend
- `[~]` partiel ou présent côté backend mais pas encore dans les interfaces
- `[ ]` à implémenter

## 1. API existantes

### Socle et comptes

- [x] `GET /api/v1/health/`
- [x] `GET /api/v1/schema/`
- [x] `POST /api/v1/auth/register/`
- [x] `POST /api/v1/auth/login/`
- [x] `POST /api/v1/auth/refresh/`
- [x] `GET /api/v1/auth/me/`
- [x] `GET/POST /api/v1/auth/admin/users/`
- [x] `GET/PATCH/DELETE /api/v1/auth/admin/users/{id}/`
- [x] Récupération de mot de passe via API

### Registre

- [x] CRUD et validation des propriétaires
- [x] CRUD et validation des chauffeurs
- [x] CRUD et validation des véhicules
- [x] CRUD et validation des documents
- [x] CRUD des associations véhicule/chauffeur
- [ ] Historique complet des associations et relèves exposé au mobile/web

### Contrôle et synchronisation

- [x] `GET /api/v1/vehicles/{id}/qr/`
- [x] `GET /api/v1/drivers/{id}/qr/`
- [x] `POST /api/v1/qr/verify/`
- [x] `POST /api/v1/qr/{id}/revoke/`
- [x] `GET/POST /api/v1/inspections/`
- [x] `GET /api/v1/inspections/{id}/`
- [x] `GET /api/v1/sync/pull/`
- [x] `POST /api/v1/sync/push/` avec idempotence, doublons et conflits
- [x] Synchronisation idempotente des signalements dans `sync/push/`

### Mobilité et analytics

- [x] `POST /api/v1/shifts/start/`
- [x] `POST /api/v1/shifts/end/`
- [x] `GET /api/v1/shifts/`
- [x] `GET/POST /api/v1/traffic-counts/`
- [x] `GET /api/v1/analytics/overview/`
- [x] `GET /api/v1/analytics/heatmap/`
- [x] `GET /api/v1/analytics/anomalies/`
- [x] `GET /api/v1/analytics/traffic/`
- [x] `POST /api/v1/analytics/simulate/`

### Notifications et IA

- [x] `GET /api/v1/notifications/`
- [x] `GET /api/v1/notifications/unread-count/`
- [x] `POST /api/v1/notifications/{id}/read/`
- [x] `POST /api/v1/notifications/read-all/`
- [ ] Préférences de notifications
- [ ] Enregistrement optionnel des appareils/push Expo
- [x] `POST /api/v1/ai/chat/`
- [x] `POST /api/v1/ai/verify/`
- [x] `POST /api/v1/ai/fraud/`
- [x] `POST /api/v1/ai/mobility/`
- [x] `POST /api/v1/ai/advice/`
- [x] `POST /api/v1/ai/report/`
- [x] `GET /api/v1/ai/history/` et détail

## 2. Fonctionnalités intégrées — titres officiels et signalements

### Titres officiels F14

- [x] Modèles `issued_documents` et `certificate_templates`
- [x] Numérotation séquentielle annuelle `CC-AAAA-NNNNNN` / `AE-AAAA-NNNNNN`
- [x] Génération PDF asynchrone après validation municipale
- [x] Empreinte SHA-256 et stockage privé
- [x] QR de vérification sans donnée personnelle
- [x] Téléchargement, vérification, révocation et renouvellement
- [x] Notifications internes d'émission, d'échec et d'expiration J-30/J-7/J-1/J

### Signalements F15

- [x] Modèle `authority_reports`
- [x] Motifs officiels : document, identité, association, QR, falsification,
      doublon, autre
- [x] Création par un policier depuis le résultat d'un contrôle
- [x] Cible : véhicule, chauffeur, propriétaire, document ou association dans l'API
- [x] Description, position et maximum trois preuves privées
- [x] Synchronisation hors ligne idempotente, avec reprise des preuves
- [x] Prise en charge et décision municipale : confirmer/classer
- [x] Notifications internes à la mairie, au policier et au titulaire après décision
- [x] Ne jamais suspendre ou sanctionner automatiquement

### Mobile policier

- [x] Expo Camera et double scan réel avec vérification QR en ligne/hors ligne
- [~] Vérifier localement signature, révocation et statut ; le snapshot ne contient pas les dates détaillées des pièces
- [x] Capturer et persister le point GPS réel du contrôle; le serveur l'exige à la synchronisation
- [x] Persister la file hors ligne et le snapshot minimal du registre dans SQLite
- [x] Consommer `sync/pull/` et mettre en cache les clés publiques, révocations et associations
- [x] Synchroniser `sync/push/` au retour réseau avec reprise idempotente
- [~] Contrôle réel QR + GPS livré ; l'observation reste locale car absente du contrat `sync/push/`
- [x] Ajouter le formulaire et la file SQLite hors ligne des signalements, avec preuves photo privées
- [~] Ajouter comptage 5/10/15 minutes, GPS, correction et synchronisation : saisie durée/GPS et envoi serveur disponibles ; correction et hors-ligne à faire
- [~] Notifications serveur consultables et alertes locales de synchronisation opt-in ; push serveur à faire

### Dashboard web

- [~] Connexion admin et gestion des comptes administrateurs
- [ ] Espaces propriétaire et chauffeur
- [ ] Registre et validation municipale
- [x] Gestion des documents et titres officiels
- [~] File des signalements, décisions municipales et consultation authentifiée des preuves; recette d'accès par rôle à faire
- [~] Observatoire : dashboard admin refondu avec proportions du parc, anomalies et trafic ; panneaux Analytics accessibles via `/analyses` (zone, points heatmap et simulation). Export CSV reste à faire.
- [x] Centre de notifications
- [x] Assistant IA avec sources et limites visibles
- [x] Vérifier que les comptes `POLICE` restent exclus du dashboard

## 3. Recette bout-en-bout

- [ ] Créer un véhicule avec deux chauffeurs associés
- [ ] Valider les dossiers et générer les deux titres officiels
- [ ] Vérifier les QR valide, expiré et révoqué
- [ ] Se connecter dans l'app avec un compte `POLICE`
- [ ] Télécharger le cache et les clés publiques
- [ ] Faire un contrôle hors ligne avec résultat, GPS et observation
- [ ] Créer un signalement hors ligne avec une preuve
- [ ] Reconnecter puis synchroniser sans doublon
- [ ] Vérifier les notifications ciblées web/mobile
- [ ] Répéter un comptage et afficher la carte
- [ ] Vérifier les permissions avec un compte d'un autre rôle
- [ ] Tester une réponse IA avec sources, limites et panne Gemini

## 4. Vérifications à chaque merge

- [ ] `docker compose config -q`
- [ ] `docker compose exec backend python manage.py migrate`
- [ ] `docker compose exec backend pytest`
- [ ] `cd mobile && npm exec tsc -- --noEmit`
- [ ] `cd web && npm test -- --watch=false`
- [ ] Vérifier `git status`, les migrations et le schéma OpenAPI
- [ ] Mettre à jour cette TODO et la documentation de validation
