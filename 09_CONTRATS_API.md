# Contrats API REST — Mobi’501
Version proposée 2.1 — exemples contractuels, pas des réponses capturées sur un serveur. Tous les chemins sont préfixés par `/api/v1`. Les UUID et dates sont fictifs.
## Conventions
JSON objet direct ; listes paginées `count,next,previous,results`, page_size 20 (max 100). JWT Bearer sauf health, register, login, refresh. Rôles et propriété vérifiés côté serveur. Dates UTC, GeoJSON longitude/latitude. `is_compliant` peut être null si inconnu. Les exemples sont illustratifs mais les clés/types constituent le contrat. Les fichiers sont multipart et privés.
Erreurs communes : 400 validation, 401 authentification, 403 rôle, 404 objet absent ou hors périmètre, 409 conflit métier, 429 limite, 503 dépendance indisponible. Format unique :
```json
{
  "code": "VALIDATION_ERROR",
  "message": "Données invalides",
  "details": {
    "field": [
      "Valeur invalide"
    ]
  }
}
```
Pour les erreurs sans champ, details = {}. 204 sans corps. Aucun endpoint ne doit renvoyer de secret, mot de passe ou trace interne. Les exemples de tokens sont des placeholders.

## core

### GET `/health/` — 200
Accès : public ; 503 si DB indisponible.
Entrée : aucun corps.
Réponse :
```json
{
  "status": "ok",
  "database": "ok"
}
```

### GET `/schema/` — 200
Accès : équipe ; exemple abrégé, JSON OpenAPI complet généré.
Entrée : aucun corps.
Réponse :
```json
{
  "openapi": "3.0.3",
  "info": {
    "title": "Mobi501",
    "version": "1.0"
  },
  "paths": {}
}
```

## accounts

### POST `/auth/register/` — 201
Accès : public.
Entrée : email,password,role OWNER ou DRIVER.
Réponse :
```json
{
  "id": "b54818b0-857a-4b48-b22a-d40f45f84219",
  "email": "demo@example.test",
  "role": "OWNER"
}
```

### POST `/auth/login/` — 200
Accès : public.
Entrée : email,password.
Réponse :
```json
{
  "access": "<jwt>",
  "refresh": "<jwt>"
}
```

### POST `/auth/refresh/` — 200
Accès : refresh valide.
Entrée : refresh.
Réponse :
```json
{
  "access": "<jwt>",
  "refresh": "<jwt>"
}
```

### GET `/auth/me/` — 200
Accès : authentifié.
Entrée : aucun corps.
Réponse :
```json
{
  "id": "b54818b0-857a-4b48-b22a-d40f45f84219",
  "email": "demo@example.test",
  "role": "OWNER"
}
```

## registry

### GET `/owners/` — 200
Accès : propriétaire/chauffeur concerné ou mairie selon opération ; police lecture minimale via control.
Entrée : query page,page_size.
Réponse :
```json
{
  "count": 1,
  "next": null,
  "previous": null,
  "results": [
    {
      "id": "b54818b0-857a-4b48-b22a-d40f45f84219",
      "user_id": "c7808e54-1925-423f-8a39-efb2e08e0351",
      "first_name": "Demo",
      "last_name": "Fictif",
      "phone": "+261 34 00 000 00",
      "status": "ACTIVE"
    }
  ]
}
```

### POST `/owners/` — 201
Accès : propriétaire/chauffeur concerné ou mairie selon opération ; police lecture minimale via control.
Entrée : profil du compte courant.
Réponse :
```json
{
  "id": "b54818b0-857a-4b48-b22a-d40f45f84219",
  "user_id": "c7808e54-1925-423f-8a39-efb2e08e0351",
  "first_name": "Demo",
  "last_name": "Fictif",
  "phone": "+261 34 00 000 00",
  "status": "ACTIVE"
}
```

### GET `/owners/{id}/` — 200
Accès : propriétaire/chauffeur concerné ou mairie selon opération ; police lecture minimale via control.
Entrée : aucun corps.
Réponse :
```json
{
  "id": "b54818b0-857a-4b48-b22a-d40f45f84219",
  "user_id": "c7808e54-1925-423f-8a39-efb2e08e0351",
  "first_name": "Demo",
  "last_name": "Fictif",
  "phone": "+261 34 00 000 00",
  "status": "ACTIVE"
}
```

### PATCH `/owners/{id}/` — 200
Accès : propriétaire/chauffeur concerné ou mairie selon opération ; police lecture minimale via control.
Entrée : first_name et last_name (150 caractères maximum), phone (32 caractères maximum, chiffres, espaces, parenthèses, tirets et + initial). Champs facultatifs et effaçables avec une chaîne vide ; statut exclu.
Réponse :
```json
{
  "id": "b54818b0-857a-4b48-b22a-d40f45f84219",
  "user_id": "c7808e54-1925-423f-8a39-efb2e08e0351",
  "first_name": "Demo",
  "last_name": "Fictif",
  "phone": "+261 34 00 000 00",
  "status": "ACTIVE"
}
```

### POST `/owners/{id}/validate/` — 200
Accès : agent municipal/admin.
Entrée : decision APPROVE ou REJECT, reason si refus ; statut REJECTED en cas de refus.
Réponse :
```json
{
  "id": "b54818b0-857a-4b48-b22a-d40f45f84219",
  "user_id": "c7808e54-1925-423f-8a39-efb2e08e0351",
  "first_name": "Demo",
  "last_name": "Fictif",
  "phone": "+261 34 00 000 00",
  "status": "ACTIVE"
}
```

### GET `/drivers/` — 200
Accès : propriétaire/chauffeur concerné ou mairie selon opération ; police lecture minimale via control.
Entrée : query page,page_size.
Réponse :
```json
{
  "count": 1,
  "next": null,
  "previous": null,
  "results": [
    {
      "id": "c7808e54-1925-423f-8a39-efb2e08e0351",
      "user_id": "b54818b0-857a-4b48-b22a-d40f45f84219",
      "first_name": "Demo",
      "last_name": "Fictif",
      "phone": "+261 34 00 000 00",
      "status": "ACTIVE"
    }
  ]
}
```

### POST `/drivers/` — 201
Accès : propriétaire/chauffeur concerné ou mairie selon opération ; police lecture minimale via control.
Entrée : profil du compte courant.
Réponse :
```json
{
  "id": "c7808e54-1925-423f-8a39-efb2e08e0351",
  "user_id": "b54818b0-857a-4b48-b22a-d40f45f84219",
  "first_name": "Demo",
  "last_name": "Fictif",
  "phone": "+261 34 00 000 00",
  "status": "ACTIVE"
}
```

### GET `/drivers/{id}/` — 200
Accès : propriétaire/chauffeur concerné ou mairie selon opération ; police lecture minimale via control.
Entrée : aucun corps.
Réponse :
```json
{
  "id": "c7808e54-1925-423f-8a39-efb2e08e0351",
  "user_id": "b54818b0-857a-4b48-b22a-d40f45f84219",
  "first_name": "Demo",
  "last_name": "Fictif",
  "phone": "+261 34 00 000 00",
  "status": "ACTIVE"
}
```

### PATCH `/drivers/{id}/` — 200
Accès : propriétaire/chauffeur concerné ou mairie selon opération ; police lecture minimale via control.
Entrée : first_name et last_name (150 caractères maximum), phone (32 caractères maximum, chiffres, espaces, parenthèses, tirets et + initial). Champs facultatifs et effaçables avec une chaîne vide ; statut exclu.
Réponse :
```json
{
  "id": "c7808e54-1925-423f-8a39-efb2e08e0351",
  "user_id": "b54818b0-857a-4b48-b22a-d40f45f84219",
  "first_name": "Demo",
  "last_name": "Fictif",
  "phone": "+261 34 00 000 00",
  "status": "ACTIVE"
}
```

### POST `/drivers/{id}/validate/` — 200
Accès : agent municipal/admin.
Entrée : decision APPROVE ou REJECT, reason si refus ; statut REJECTED en cas de refus.
Réponse :
```json
{
  "id": "c7808e54-1925-423f-8a39-efb2e08e0351",
  "user_id": "b54818b0-857a-4b48-b22a-d40f45f84219",
  "first_name": "Demo",
  "last_name": "Fictif",
  "phone": "+261 34 00 000 00",
  "status": "ACTIVE"
}
```

### GET `/vehicles/` — 200
Accès : propriétaire/chauffeur concerné ou mairie selon opération ; police lecture minimale via control.
Entrée : query page,page_size.
Réponse :
```json
{
  "count": 1,
  "next": null,
  "previous": null,
  "results": [
    {
      "id": "b54818b0-857a-4b48-b22a-d40f45f84219",
      "registration_number": "TM-501-0001",
      "type": "TUK_TUK",
      "owner_id": "c7808e54-1925-423f-8a39-efb2e08e0351",
      "status": "ACTIVE",
      "is_compliant": true
    }
  ]
}
```

### POST `/vehicles/` — 201
Accès : propriétaire/chauffeur concerné ou mairie selon opération ; police lecture minimale via control.
Entrée : type,registration_number,zone déclarée optionnelle.
Réponse :
```json
{
  "id": "b54818b0-857a-4b48-b22a-d40f45f84219",
  "registration_number": "TM-501-0001",
  "type": "TUK_TUK",
  "owner_id": "c7808e54-1925-423f-8a39-efb2e08e0351",
  "status": "ACTIVE",
  "is_compliant": true
}
```

### GET `/vehicles/{id}/` — 200
Accès : propriétaire/chauffeur concerné ou mairie selon opération ; police lecture minimale via control.
Entrée : aucun corps.
Réponse :
```json
{
  "id": "b54818b0-857a-4b48-b22a-d40f45f84219",
  "registration_number": "TM-501-0001",
  "type": "TUK_TUK",
  "owner_id": "c7808e54-1925-423f-8a39-efb2e08e0351",
  "status": "ACTIVE",
  "is_compliant": true
}
```

### PATCH `/vehicles/{id}/` — 200
Accès : propriétaire/chauffeur concerné ou mairie selon opération ; police lecture minimale via control.
Entrée : champs métier modifiables seulement ; statut exclu.
Réponse :
```json
{
  "id": "b54818b0-857a-4b48-b22a-d40f45f84219",
  "registration_number": "TM-501-0001",
  "type": "TUK_TUK",
  "owner_id": "c7808e54-1925-423f-8a39-efb2e08e0351",
  "status": "ACTIVE",
  "is_compliant": true
}
```

### POST `/vehicles/{id}/validate/` — 200
Accès : agent municipal/admin.
Entrée : decision APPROVE ou REJECT, reason si refus ; statut REJECTED en cas de refus.
Réponse :
```json
{
  "id": "b54818b0-857a-4b48-b22a-d40f45f84219",
  "registration_number": "TM-501-0001",
  "type": "TUK_TUK",
  "owner_id": "c7808e54-1925-423f-8a39-efb2e08e0351",
  "status": "ACTIVE",
  "is_compliant": true
}
```

### GET `/documents/` — 200
Accès : propriétaire/chauffeur concerné ou mairie selon opération ; police lecture minimale via control.
Entrée : query page,page_size.
Réponse :
```json
{
  "count": 1,
  "next": null,
  "previous": null,
  "results": [
    {
      "id": "b54818b0-857a-4b48-b22a-d40f45f84219",
      "vehicle_id": "c7808e54-1925-423f-8a39-efb2e08e0351",
      "driver_id": null,
      "type": "OPERATING_PERMIT",
      "expires_on": "2027-01-01",
      "status": "ACTIVE"
    }
  ]
}
```

### POST `/documents/` — 201
Accès : propriétaire/chauffeur concerné ou mairie selon opération ; police lecture minimale via control.
Entrée : vehicle_id ou driver_id,type,expires_on,file multipart.
Réponse :
```json
{
  "id": "b54818b0-857a-4b48-b22a-d40f45f84219",
  "vehicle_id": "c7808e54-1925-423f-8a39-efb2e08e0351",
  "driver_id": null,
  "type": "OPERATING_PERMIT",
  "expires_on": "2027-01-01",
  "status": "ACTIVE"
}
```

### GET `/documents/{id}/` — 200
Accès : propriétaire/chauffeur concerné ou mairie selon opération ; police lecture minimale via control.
Entrée : aucun corps.
Réponse :
```json
{
  "id": "b54818b0-857a-4b48-b22a-d40f45f84219",
  "vehicle_id": "c7808e54-1925-423f-8a39-efb2e08e0351",
  "driver_id": null,
  "type": "OPERATING_PERMIT",
  "expires_on": "2027-01-01",
  "status": "ACTIVE"
}
```

### PATCH `/documents/{id}/` — 200
Accès : propriétaire/chauffeur concerné ou mairie selon opération ; police lecture minimale via control.
Entrée : champs métier modifiables seulement ; statut exclu.
Réponse :
```json
{
  "id": "b54818b0-857a-4b48-b22a-d40f45f84219",
  "vehicle_id": "c7808e54-1925-423f-8a39-efb2e08e0351",
  "driver_id": null,
  "type": "OPERATING_PERMIT",
  "expires_on": "2027-01-01",
  "status": "ACTIVE"
}
```

### POST `/documents/{id}/validate/` — 200
Accès : agent municipal/admin.
Entrée : decision APPROVE ou REJECT, reason si refus ; statut REJECTED en cas de refus.
Réponse :
```json
{
  "id": "b54818b0-857a-4b48-b22a-d40f45f84219",
  "vehicle_id": "c7808e54-1925-423f-8a39-efb2e08e0351",
  "driver_id": null,
  "type": "OPERATING_PERMIT",
  "expires_on": "2027-01-01",
  "status": "ACTIVE"
}
```

### GET `/assignments/` — 200
Accès : propriétaire/chauffeur concerné ou mairie selon opération ; police lecture minimale via control.
Entrée : query page,page_size.
Réponse :
```json
{
  "count": 1,
  "next": null,
  "previous": null,
  "results": [
    {
      "id": "b54818b0-857a-4b48-b22a-d40f45f84219",
      "vehicle_id": "c7808e54-1925-423f-8a39-efb2e08e0351",
      "driver_id": "b54818b0-857a-4b48-b22a-d40f45f84219",
      "starts_at": "2026-12-03T07:00:00Z",
      "ends_at": null
    }
  ]
}
```

### POST `/assignments/` — 201
Accès : propriétaire/chauffeur concerné ou mairie selon opération ; police lecture minimale via control.
Entrée : vehicle_id,driver_id,starts_at,ends_at optionnel.
Réponse :
```json
{
  "id": "b54818b0-857a-4b48-b22a-d40f45f84219",
  "vehicle_id": "c7808e54-1925-423f-8a39-efb2e08e0351",
  "driver_id": "b54818b0-857a-4b48-b22a-d40f45f84219",
  "starts_at": "2026-12-03T07:00:00Z",
  "ends_at": null
}
```

### GET `/assignments/{id}/` — 200
Accès : propriétaire/chauffeur concerné ou mairie selon opération ; police lecture minimale via control.
Entrée : aucun corps.
Réponse :
```json
{
  "id": "b54818b0-857a-4b48-b22a-d40f45f84219",
  "vehicle_id": "c7808e54-1925-423f-8a39-efb2e08e0351",
  "driver_id": "b54818b0-857a-4b48-b22a-d40f45f84219",
  "starts_at": "2026-12-03T07:00:00Z",
  "ends_at": null
}
```

### PATCH `/assignments/{id}/` — 200
Accès : propriétaire/chauffeur concerné ou mairie selon opération ; police lecture minimale via control.
Entrée : champs métier modifiables seulement ; statut exclu.
Réponse :
```json
{
  "id": "b54818b0-857a-4b48-b22a-d40f45f84219",
  "vehicle_id": "c7808e54-1925-423f-8a39-efb2e08e0351",
  "driver_id": "b54818b0-857a-4b48-b22a-d40f45f84219",
  "starts_at": "2026-12-03T07:00:00Z",
  "ends_at": null
}
```

## control

### POST `/vehicles/{id}/qr/` — 201
Accès : mairie/admin.
Entrée : aucun ; 409 si non validé.
Réponse :
```json
{
  "id": "b54818b0-857a-4b48-b22a-d40f45f84219",
  "subject_id": "c7808e54-1925-423f-8a39-efb2e08e0351",
  "subject_type": "VEHICLE",
  "token": "<signed-token>",
  "issued_at": "2026-12-03T07:00:00Z"
}
```

### GET `/vehicles/{id}/qr/` — 200
Accès : propriétaire concerné/mairie.
Entrée : aucun corps.
Réponse :
```json
{
  "id": "b54818b0-857a-4b48-b22a-d40f45f84219",
  "subject_id": "c7808e54-1925-423f-8a39-efb2e08e0351",
  "subject_type": "VEHICLE",
  "token": "<signed-token>",
  "issued_at": "2026-12-03T07:00:00Z"
}
```

### POST `/drivers/{id}/qr/` — 201
Accès : mairie/admin.
Entrée : aucun corps.
Réponse :
```json
{
  "id": "b54818b0-857a-4b48-b22a-d40f45f84219",
  "subject_id": "c7808e54-1925-423f-8a39-efb2e08e0351",
  "subject_type": "DRIVER",
  "token": "<signed-token>",
  "issued_at": "2026-12-03T07:00:00Z"
}
```

### GET `/drivers/{id}/qr/` — 200
Accès : chauffeur concerné/mairie.
Entrée : aucun corps.
Réponse :
```json
{
  "id": "b54818b0-857a-4b48-b22a-d40f45f84219",
  "subject_id": "c7808e54-1925-423f-8a39-efb2e08e0351",
  "subject_type": "DRIVER",
  "token": "<signed-token>",
  "issued_at": "2026-12-03T07:00:00Z"
}
```

### POST `/qr/{id}/revoke/` — 200
Accès : mairie/admin.
Entrée : reason.
Réponse :
```json
{
  "id": "b54818b0-857a-4b48-b22a-d40f45f84219",
  "revoked_at": "2026-12-03T07:00:00Z"
}
```

### POST `/qr/verify/` — 200
Accès : police/mairie.
Entrée : vehicle_token,driver_token.
Réponse :
```json
{
  "result": "COMPLIANT",
  "vehicle_id": "b54818b0-857a-4b48-b22a-d40f45f84219",
  "driver_id": "c7808e54-1925-423f-8a39-efb2e08e0351",
  "reason_codes": [],
  "checked_at": "2026-12-03T07:00:00Z"
}
```

### POST `/inspections/` — 201
Accès : police.
Entrée : client_id,vehicle_token,driver_token,inspected_at,location.
Réponse :
```json
{
  "id": "b54818b0-857a-4b48-b22a-d40f45f84219",
  "client_id": "c7808e54-1925-423f-8a39-efb2e08e0351",
  "vehicle_id": "b54818b0-857a-4b48-b22a-d40f45f84219",
  "driver_id": "c7808e54-1925-423f-8a39-efb2e08e0351",
  "inspected_at": "2026-12-03T07:00:00Z",
  "location": {
    "type": "Point",
    "coordinates": [
      49.4,
      -18.15
    ]
  },
  "result": "COMPLIANT",
  "reason_codes": []
}
```

### GET `/inspections/` — 200
Accès : police ses contrôles/mairie.
Entrée : query page,page_size.
Réponse :
```json
{
  "count": 1,
  "next": null,
  "previous": null,
  "results": [
    {
      "id": "b54818b0-857a-4b48-b22a-d40f45f84219",
      "client_id": "c7808e54-1925-423f-8a39-efb2e08e0351",
      "vehicle_id": "b54818b0-857a-4b48-b22a-d40f45f84219",
      "driver_id": "c7808e54-1925-423f-8a39-efb2e08e0351",
      "inspected_at": "2026-12-03T07:00:00Z",
      "location": {
        "type": "Point",
        "coordinates": [
          49.4,
          -18.15
        ]
      },
      "result": "COMPLIANT",
      "reason_codes": []
    }
  ]
}
```

### GET `/inspections/{id}/` — 200
Accès : police concernée/mairie.
Entrée : aucun corps.
Réponse :
```json
{
  "id": "b54818b0-857a-4b48-b22a-d40f45f84219",
  "client_id": "c7808e54-1925-423f-8a39-efb2e08e0351",
  "vehicle_id": "b54818b0-857a-4b48-b22a-d40f45f84219",
  "driver_id": "c7808e54-1925-423f-8a39-efb2e08e0351",
  "inspected_at": "2026-12-03T07:00:00Z",
  "location": {
    "type": "Point",
    "coordinates": [
      49.4,
      -18.15
    ]
  },
  "result": "COMPLIANT",
  "reason_codes": []
}
```

### GET `/sync/pull/` — 200
Accès : police.
Entrée : snapshot complet MVP.
Réponse :
```json
{
  "snapshot_at": "2026-12-03T07:00:00Z",
  "vehicles": [
    {
      "id": "b54818b0-857a-4b48-b22a-d40f45f84219",
      "registration_number": "TM-501-0001",
      "type": "TUK_TUK",
      "owner_id": "c7808e54-1925-423f-8a39-efb2e08e0351",
      "status": "ACTIVE",
      "is_compliant": true
    }
  ],
  "drivers": [
    {
      "id": "c7808e54-1925-423f-8a39-efb2e08e0351",
      "user_id": "b54818b0-857a-4b48-b22a-d40f45f84219",
      "status": "ACTIVE"
    }
  ],
  "assignments": [
    {
      "id": "b54818b0-857a-4b48-b22a-d40f45f84219",
      "vehicle_id": "c7808e54-1925-423f-8a39-efb2e08e0351",
      "driver_id": "b54818b0-857a-4b48-b22a-d40f45f84219",
      "starts_at": "2026-12-03T07:00:00Z",
      "ends_at": null
    }
  ],
  "revoked_qr_ids": [],
  "public_keys": [
    {
      "kid": "demo",
      "key": "<public-key>"
    }
  ],
  "max_age_seconds": 86400
}
```

### POST `/sync/push/` — 200
Accès : police.
Entrée : items: liste des entrées inspection ; statuts ACCEPTED/DUPLICATE/CONFLICT/REJECTED.
Réponse :
```json
{
  "results": [
    {
      "client_id": "c7808e54-1925-423f-8a39-efb2e08e0351",
      "status": "ACCEPTED",
      "inspection_id": "b54818b0-857a-4b48-b22a-d40f45f84219",
      "reason_code": null
    }
  ]
}
```

## mobility

### POST `/shifts/start/` — 201
Accès : chauffeur concerné/propriétaire autorisé.
Entrée : assignment_id,started_at.
Réponse :
```json
{
  "id": "b54818b0-857a-4b48-b22a-d40f45f84219",
  "assignment_id": "c7808e54-1925-423f-8a39-efb2e08e0351",
  "started_at": "2026-12-03T07:00:00Z",
  "ended_at": null,
  "overlap_detected": false
}
```

### POST `/shifts/end/` — 200
Accès : chauffeur concerné/propriétaire autorisé.
Entrée : shift_id,ended_at.
Réponse :
```json
{
  "id": "b54818b0-857a-4b48-b22a-d40f45f84219",
  "assignment_id": "c7808e54-1925-423f-8a39-efb2e08e0351",
  "started_at": "2026-12-03T07:00:00Z",
  "ended_at": "2026-12-03T09:00:00Z",
  "overlap_detected": false
}
```

### GET `/shifts/` — 200
Accès : concerné/mairie.
Entrée : query page,page_size.
Réponse :
```json
{
  "count": 1,
  "next": null,
  "previous": null,
  "results": [
    {
      "id": "b54818b0-857a-4b48-b22a-d40f45f84219",
      "assignment_id": "c7808e54-1925-423f-8a39-efb2e08e0351",
      "started_at": "2026-12-03T07:00:00Z",
      "ended_at": null,
      "overlap_detected": false
    }
  ]
}
```

### POST `/traffic-counts/` — 201
Accès : police/agent municipal.
Entrée : started_at,duration_minutes,tuk_count,cyclo_count,location ; zone optionnelle (identifiant textuel).
Réponse :
```json
{
  "id": "b54818b0-857a-4b48-b22a-d40f45f84219",
  "started_at": "2026-12-03T07:00:00Z",
  "duration_minutes": 5,
  "tuk_count": 12,
  "cyclo_count": 8,
  "zone": "centre",
  "location": {
    "type": "Point",
    "coordinates": [
      49.4,
      -18.15
    ]
  }
}
```

### GET `/traffic-counts/` — 200
Accès : police/mairie/décideur.
Entrée : query page,page_size.
Réponse :
```json
{
  "count": 1,
  "next": null,
  "previous": null,
  "results": [
    {
      "id": "b54818b0-857a-4b48-b22a-d40f45f84219",
      "started_at": "2026-12-03T07:00:00Z",
      "duration_minutes": 5,
      "tuk_count": 12,
      "cyclo_count": 8,
      "zone": "centre",
      "location": {
        "type": "Point",
        "coordinates": [
          49.4,
          -18.15
        ]
      }
    }
  ]
}
```

## analytics

### GET `/analytics/overview/` — 200
Accès : mairie/décideur/admin.
Entrée : query from,to,zone.
Réponse :
```json
{
  "period": {
    "from": "2026-12-01",
    "to": "2026-12-03"
  },
  "limitations": [
    "Observations partielles"
  ],
  "active_vehicles": 12,
  "compliant": 8,
  "non_compliant": 2,
  "unknown": 2
}
```

### GET `/analytics/heatmap/` — 200
Accès : mairie/décideur/admin.
Entrée : query from,to,source inspections ou traffic_counts.
Réponse :
```json
{
  "period": {
    "from": "2026-12-01",
    "to": "2026-12-03"
  },
  "limitations": [
    "Observations partielles"
  ],
  "source": "traffic_counts",
  "features": {
    "type": "FeatureCollection",
    "features": [
      {
        "type": "Feature",
        "geometry": {
          "type": "Point",
          "coordinates": [
            49.4,
            -18.15
          ]
        },
        "properties": {
          "count": 20
        }
      }
    ]
  }
}
```

### GET `/analytics/anomalies/` — 200
Accès : mairie/décideur/admin.
Entrée : query from,to,page.
Réponse :
```json
{
  "count": 1,
  "next": null,
  "previous": null,
  "results": [
    {
      "id": "b54818b0-857a-4b48-b22a-d40f45f84219",
      "type": "DUPLICATE_REGISTRATION",
      "reference_id": "c7808e54-1925-423f-8a39-efb2e08e0351",
      "status": "SUSPECTED"
    }
  ]
}
```

### GET `/analytics/traffic/` — 200
Accès : mairie/décideur/admin.
Entrée : query from,to,zone.
Réponse :
```json
{
  "period": {
    "from": "2026-12-01",
    "to": "2026-12-03"
  },
  "limitations": [
    "Observations partielles"
  ],
  "observations": 1,
  "tuk_count": 12,
  "cyclo_count": 8,
  "observed_minutes": 5
}
```

### POST `/analytics/simulation/` — 200
Accès : mairie/décideur/admin.
Entrée : proposed_quota entier positif ou nul.
Réponse :
```json
{
  "current_active": 12,
  "proposed_quota": 15,
  "difference": 3,
  "limitations": [
    "Scénario arithmétique, pas une recommandation automatique"
  ]
}
```

## notifications

### GET `/notifications/` — 200
Accès : destinataire.
Entrée : query unread,page,page_size.
Réponse :
```json
{
  "count": 1,
  "next": null,
  "previous": null,
  "results": [
    {
      "id": "b54818b0-857a-4b48-b22a-d40f45f84219",
      "type": "DOCUMENT_EXPIRING",
      "message": "Autorisation bientôt expirée",
      "reference_id": "c7808e54-1925-423f-8a39-efb2e08e0351",
      "created_at": "2026-12-03T07:00:00Z",
      "read_at": null
    }
  ]
}
```

### GET `/notifications/unread-count/` — 200
Accès : destinataire.
Entrée : aucun corps.
Réponse :
```json
{
  "count": 1
}
```

### POST `/notifications/{id}/read/` — 200
Accès : destinataire.
Entrée : aucun corps.
Réponse :
```json
{
  "id": "b54818b0-857a-4b48-b22a-d40f45f84219",
  "type": "DOCUMENT_EXPIRING",
  "message": "Autorisation bientôt expirée",
  "reference_id": "c7808e54-1925-423f-8a39-efb2e08e0351",
  "created_at": "2026-12-03T07:00:00Z",
  "read_at": "2026-12-03T07:00:00Z"
}
```

### POST `/notifications/read-all/` — 200
Accès : destinataire.
Entrée : aucun corps.
Réponse :
```json
{
  "updated_count": 1
}
```

## ai_agents

### POST `/ai/chat/` — 200
Accès : mairie/décideur/admin.
Entrée : question.
Réponse :
```json
{
  "id": "b54818b0-857a-4b48-b22a-d40f45f84219",
  "agent": "MobiAssistant",
  "status": "SUCCEEDED",
  "answer": "12 véhicules actifs.",
  "sources": [
    {
      "tool": "get_vehicle_statistics",
      "count": 12
    }
  ],
  "limitations": [
    "Données du registre uniquement"
  ],
  "created_at": "2026-12-03T07:00:00Z"
}
```

### POST `/ai/verify/` — 200
Accès : mairie/décideur/admin.
Entrée : document_id.
Réponse :
```json
{
  "id": "b54818b0-857a-4b48-b22a-d40f45f84219",
  "agent": "MobiVerify",
  "status": "SUCCEEDED",
  "answer": "12 véhicules actifs.",
  "sources": [
    {
      "tool": "get_vehicle_statistics",
      "count": 12
    }
  ],
  "limitations": [
    "Données du registre uniquement"
  ],
  "created_at": "2026-12-03T07:00:00Z"
}
```

### POST `/ai/fraud/` — 200
Accès : mairie/décideur/admin.
Entrée : reference_id.
Réponse :
```json
{
  "id": "b54818b0-857a-4b48-b22a-d40f45f84219",
  "agent": "MobiFraud",
  "status": "SUCCEEDED",
  "answer": "12 véhicules actifs.",
  "sources": [
    {
      "tool": "get_vehicle_statistics",
      "count": 12
    }
  ],
  "limitations": [
    "Données du registre uniquement"
  ],
  "created_at": "2026-12-03T07:00:00Z"
}
```

### POST `/ai/mobility/` — 200
Accès : mairie/décideur/admin.
Entrée : from,to,zone optionnelle.
Réponse :
```json
{
  "id": "b54818b0-857a-4b48-b22a-d40f45f84219",
  "agent": "MobiPulse",
  "status": "SUCCEEDED",
  "answer": "12 véhicules actifs.",
  "sources": [
    {
      "tool": "get_vehicle_statistics",
      "count": 12
    }
  ],
  "limitations": [
    "Données du registre uniquement"
  ],
  "created_at": "2026-12-03T07:00:00Z"
}
```

### POST `/ai/advice/` — 200
Accès : mairie/décideur/admin.
Entrée : proposed_quota.
Réponse :
```json
{
  "id": "b54818b0-857a-4b48-b22a-d40f45f84219",
  "agent": "MobiAdvisor",
  "status": "SUCCEEDED",
  "answer": "12 véhicules actifs.",
  "sources": [
    {
      "tool": "get_vehicle_statistics",
      "count": 12
    }
  ],
  "limitations": [
    "Données du registre uniquement"
  ],
  "created_at": "2026-12-03T07:00:00Z"
}
```

### POST `/ai/report/` — 202
Accès : mairie/décideur/admin.
Entrée : question,from,to.
Réponse :
```json
{
  "id": "b54818b0-857a-4b48-b22a-d40f45f84219",
  "agent": "MobiAssistant",
  "status": "QUEUED",
  "answer": null,
  "sources": [],
  "limitations": [],
  "created_at": "2026-12-03T07:00:00Z"
}
```

### GET `/ai/history/` — 200
Accès : auteur autorisé.
Entrée : query page,page_size.
Réponse :
```json
{
  "count": 1,
  "next": null,
  "previous": null,
  "results": [
    {
      "id": "b54818b0-857a-4b48-b22a-d40f45f84219",
      "agent": "MobiAssistant",
      "status": "SUCCEEDED",
      "answer": "12 véhicules actifs.",
      "sources": [
        {
          "tool": "get_vehicle_statistics",
          "count": 12
        }
      ],
      "limitations": [
        "Données du registre uniquement"
      ],
      "created_at": "2026-12-03T07:00:00Z"
    }
  ]
}
```

### GET `/ai/history/{id}/` — 200
Accès : auteur autorisé.
Entrée : aucun corps.
Réponse :
```json
{
  "id": "b54818b0-857a-4b48-b22a-d40f45f84219",
  "agent": "MobiAssistant",
  "status": "SUCCEEDED",
  "answer": "12 véhicules actifs.",
  "sources": [
    {
      "tool": "get_vehicle_statistics",
      "count": 12
    }
  ],
  "limitations": [
    "Données du registre uniquement"
  ],
  "created_at": "2026-12-03T07:00:00Z"
}
```

## Validation contractuelle
Les routes additionnelles (révocation, détail historique, lectures et PATCH) sont proposées pour rendre le MVP utilisable. Confirmer avant implémentation. Les actions validate renvoient le même objet avec statut ACTIVE ou REJECTED. Pour QR déjà émis, GET récupère le QR actif ; POST peut renvoyer 409. Les réponses de synchronisation et vérification peuvent contenir UNKNOWN et des codes de raison. Les résultats IA varient mais respectent le schéma ; aucun résultat métier ne doit être inventé. Générer le schéma OpenAPI réel et vérifier chaque exemple par tests DRF. Swagger UI `/api/docs/` renvoie HTML 200, non JSON.
Le cache de 24 h, les champs exacts, les rôles détaillés et les règles de validation sont des propositions à confirmer.