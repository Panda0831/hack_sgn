# TODO Mobi'501 — suivi partagé

Objectif : suivre l'écart entre les API existantes et le cahier des charges final v1.2.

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
- [ ] Récupération de mot de passe via API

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
- [ ] Synchronisation des signalements dans le même flux hors ligne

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

## 2. À implémenter — priorité P1

### Titres officiels F14

- [ ] Modèles `official_certificates` et `certificate_templates`
- [ ] Numérotation séquentielle annuelle `CC-AAAA-NNNNNN` / `AE-AAAA-NNNNNN`
- [ ] Génération PDF asynchrone après validation municipale
- [ ] Empreinte SHA-256 et stockage privé
- [ ] QR de vérification sans donnée personnelle
- [ ] Téléchargement, vérification, révocation et renouvellement
- [ ] Notifications d'émission, d'échec et d'expiration J-30/J-7/J-1/J

### Signalements F15

- [ ] Modèle `authority_reports`
- [ ] Motifs officiels : document, identité, association, QR, falsification,
      doublon, autre
- [ ] Création par un policier depuis un contrôle ou une fiche
- [ ] Cible : véhicule, chauffeur, propriétaire, document ou association
- [ ] Description, position et maximum trois preuves privées
- [ ] Synchronisation hors ligne idempotente
- [ ] Prise en charge et décision municipale : confirmer/classer
- [ ] Notification du policier et du titulaire au bon moment
- [ ] Ne jamais suspendre ou sanctionner automatiquement

### Mobile policier

- [~] Expo Camera et double scan réel : caméra QR et vérification serveur disponibles ; parcours de démonstration encore présent
- [~] Vérifier localement signature, révocation, statut et échéances : le repli vérifie le statut, les révocations et l'association ; signature et échéance du jeton restent à valider
- [~] Expo Location et point GPS réel : capture disponible à l'enregistrement ; l'envoi reste direct en ligne
- [x] Persister la file hors ligne avec Expo SecureStore
- [x] Consommer `sync/pull/` au démarrage et conserver le snapshot dans SecureStore
- [ ] Installer SQLite pour le cache minimal et la file hors ligne
- [~] Synchroniser `sync/push/` à la reconnexion avec reprise contrôlée : envoi individuel disponible, reprise automatique à la reconnexion à faire
- [~] Remplacer les contrôles fictifs par un parcours réel QR + GPS : parcours réel disponible, options de démonstration encore visibles
- [ ] Ajouter le formulaire et la file hors ligne des signalements
- [~] Ajouter comptage 5/10/15 minutes, GPS, correction et synchronisation : saisie durée/GPS et envoi serveur disponibles ; correction et hors-ligne à faire
- [~] Ajouter notifications internes et alertes locales de synchronisation : notifications serveur consultables ; alertes locales de synchronisation à faire

### Dashboard web

- [~] Connexion admin et gestion des comptes administrateurs
- [x] Aucun espace propriétaire/chauffeur web : périmètre Angular limité à `ADMIN`; l’admin consulte et gère leurs dossiers.
- [~] Registre et validation municipale disponibles dans `/registre`, avec affectations ; l’historique complet d’audit des associations manque encore côté API.
- [x] Gestion des documents propriétaires/chauffeurs/véhicules et cycle F14 dans `/registre` : émission, PDF privé, révocation, renouvellement et QR de véhicule/chauffeur. Le QR embarque un jeton signé sans donnée personnelle.
- [~] File F15 dans `/registre` : prise en charge et décision motivée disponibles ; les preuves sont comptées mais leur consultation privée n’est pas exposée à l’admin.
- [x] Observatoire et `/analyses` : zone, heatmap, simulation et export CSV.
- [x] Centre de notifications web avec lecture individuelle et globale.
- [x] Assistant IA avec sources et limites visibles dans la réponse et l’historique.
- [x] Le shell et ses routes sont réservés à `ADMIN`; garde testé contre `MUNICIPAL_AGENT`, `DECISION_MAKER`, `OWNER`, `DRIVER` et `POLICE`.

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
