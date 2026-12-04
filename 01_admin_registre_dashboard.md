# 01 — Administration, registre et tableau de bord

## Périmètre

Cette implémentation couvre l'espace interne `ADMIN` décrit dans `Mobi501_API_PAR_ROLE_v2.md`.

Elle respecte les limites suivantes :

- ADMIN peut consulter et valider les objets du registre.
- ADMIN peut émettre ou révoquer les QR lorsque les règles métier du backend l'autorisent.
- ADMIN peut consulter les analyses, notifications et l'assistance IA.
- ADMIN ne reçoit aucun pouvoir implicite de délivrance de documents administratifs.
- ADMIN ne reçoit aucun pouvoir implicite de traitement des signalements.

## Interface disponible

Les écrans suivants utilisent le même shell Angular que le tableau de bord :

- `/dashboard` : indicateurs du parc, anomalies et comptages.
- `/analyses` : filtres, heatmap, trafic et simulation de quota.
- `/registre` : propriétaires, chauffeurs, véhicules, documents et affectations.
- `/utilisateurs` : gestion des comptes administrateur.
- `/notifications` : lecture des notifications destinées au compte courant.
- `/assistance` : assistant, simulation de quota et historique privé IA.

## Endpoints utilisés

### Comptes administrateur

- `GET /api/v1/auth/admin/users/`
- `POST /api/v1/auth/admin/users/`
- `GET /api/v1/auth/admin/users/{id}/`
- `PUT /api/v1/auth/admin/users/{id}/`
- `PATCH /api/v1/auth/admin/users/{id}/`
- `DELETE /api/v1/auth/admin/users/{id}/`

### Registre

- `GET /api/v1/owners/`
- `POST /api/v1/owners/{id}/validate/`
- `GET /api/v1/drivers/`
- `POST /api/v1/drivers/{id}/validate/`
- `GET /api/v1/vehicles/`
- `POST /api/v1/vehicles/{id}/validate/`
- `POST /api/v1/vehicles/{id}/qr/`
- `GET /api/v1/documents/`
- `POST /api/v1/documents/{id}/validate/`
- `GET /api/v1/assignments/`
- `POST /api/v1/drivers/{id}/qr/`
- `POST /api/v1/qr/{id}/revoke/`

### Analyses

- `GET /api/v1/analytics/overview/`
- `GET /api/v1/analytics/heatmap/`
- `GET /api/v1/analytics/anomalies/`
- `GET /api/v1/analytics/traffic/`
- `POST /api/v1/analytics/simulation/`

### Notifications

- `GET /api/v1/notifications/`
- `GET /api/v1/notifications/unread-count/`
- `POST /api/v1/notifications/{id}/read/`
- `POST /api/v1/notifications/read-all/`

### Assistance IA

- `POST /api/v1/ai/chat/`
- `POST /api/v1/ai/mobility/`
- `POST /api/v1/ai/advice/`
- `GET /api/v1/ai/history/`

## Flux de validation

Le registre présente les dossiers avec leur statut réel :

1. `PENDING` : l'administrateur peut approuver ou refuser.
2. `APPROVE` : le backend produit une validation auditée.
3. `REJECT` : un motif est exigé avant l'appel API.
4. `ACTIVE` : les actions de QR deviennent disponibles lorsque la règle métier autorise l'émission.

Les réponses HTTP d'erreur restent visibles dans l'interface :

- `403` : opération interdite pour le compte courant.
- `409` : conflit avec l'état actuel du dossier ou du QR.
- `400` : données invalides.
- `401` : session expirée ou jeton invalide.

## Comptes de démonstration

Compte administrateur principal :

- E-mail : `admin@mobi501.test`
- Mot de passe : `Mobi501-Admin-5813`

La commande suivante recrée les données de démonstration de façon idempotente :

```bash
docker compose exec backend python manage.py seed_mobi501
```

## Validation réalisée

- Build Angular : réussi.
- Django system check : aucun problème.
- Smoke tests API admin : login, registre, notifications, historique IA et analytics HTTP `200`.
- Tests backend accounts : `24 passed`.
- Frontend et backend vérifiés sur HTTP.

## Adresses locales

- Frontend : http://127.0.0.1:14251
- Backend : http://127.0.0.1:18051

## Points restant hors périmètre

- Délivrance officielle de documents : réservée aux workflows municipaux autorisés.
- Traitement des signalements : routes proposées, non accordées à ADMIN par défaut.
- Limites du cache mobile : le GPS réel et le lecteur caméra ne sont pas encore intégrés.
