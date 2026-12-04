# Validation du module Control

## État

Le backend Control est implémenté sur `feature/control`. Il dépend des interfaces
publiques `registry.services.get_compliance_status`,
`registry.services.verify_assignment` et du rôle JWT défini par Accounts.
La migration `control/0001_initial` crée les QR et inspections ; elle dépend de
`registry/0002_secure_registry_updates` et du modèle utilisateur configuré.

## API livrée

Toutes les opérations Control du contrat sont présentes :

- `POST/GET /api/v1/vehicles/{id}/qr/` et `/api/v1/drivers/{id}/qr/`
- `POST /api/v1/qr/{id}/revoke/` et `POST /api/v1/qr/verify/`
- `GET/POST /api/v1/inspections/` et `GET /api/v1/inspections/{id}/`
- `GET/POST /api/v1/authority-reports/`, détail, ajout de preuves, prise en charge
  et décision municipale (`/take/`, `/decision/`)
- `GET /api/v1/sync/pull/` et `POST /api/v1/sync/push/`

Les QR utilisent Ed25519, un `kid` et un identifiant opaque ; seuls les sujets
actifs peuvent en recevoir. La vérification contrôle signature, type, révocation,
statut, conformité véhicule et association. Les inspections enregistrent l’agent
issu du JWT, la date et un point GeoJSON en SRID 4326. La synchronisation
recalcule les inspections reçues côté serveur et traite les `client_id` de façon
idempotente, avec conflit si le contenu diffère.

Configuration : générer les variables avec
`python manage.py generate_control_qr_key --kid dev`, conserver les anciennes
clés dans `CONTROL_QR_KEYS` lors d’une rotation et choisir la nouvelle via
`CONTROL_QR_ACTIVE_KID`. Les clés privées restent côté serveur ; le pull expose
uniquement les clés publiques et `max_age_seconds`.

Exemple de vérification HTTP (jetons émis par les routes QR) :

```http
POST /api/v1/qr/verify/
Authorization: Bearer <JWT_POLICE>
Content-Type: application/json

{"vehicle_token":"<QR_VEHICULE>","driver_token":"<QR_CHAUFFEUR>"}
```

La réponse contient `result` (`COMPLIANT`, `NON_COMPLIANT` ou `UNKNOWN`),
les identifiants résolus, `reason_codes` et `checked_at`. Pour une inspection,
`POST /api/v1/inspections/` reçoit `client_id`, les deux jetons,
`inspected_at` et `location: {"type":"Point","coordinates":[longitude,latitude]}` ;
le résultat est calculé par le serveur.

## Validation exécutée

Environnement : Docker Compose avec PostgreSQL/PostGIS.

| Vérification                                                              | Résultat                                        |
| ------------------------------------------------------------------------- | ----------------------------------------------- |
| `python manage.py check`                                                  | Réussi, aucun problème                          |
| `python manage.py makemigrations --check --dry-run`                       | Réussi, aucune migration manquante              |
| `python manage.py migrate`                                                | Réussi, aucune migration en attente             |
| `pytest apps/control/test_api.py -q`                                      | 18 tests réussis, incluant les signalements F15 |
| `pytest`                                                                  | 106 tests réussis                               |
| `ruff check .`                                                            | Réussi                                          |
| `python manage.py spectacular --file /tmp/control-schema.yaml --validate` | Réussi                                          |

Les tests HTTP couvrent l’émission et révocation, signatures altérées, QR
révoqués ou de mauvais type, droits police/mairie/propriétaire, conformité
inconnue, coordonnées invalides, rejeu idempotent, réutilisation conflictuelle
d’un UUID, rotation des clés et snapshot de synchronisation. Ils couvrent aussi
les signalements F15 : motifs officiels, cible exclusive, maximum trois preuves,
prise en charge municipale, confirmation/classement manuel et refus de toute
sanction automatique. Le test complet utilise la base de test PostGIS et valide
également l’application des migrations.

La console Angular `/registre` expose à `ADMIN` la file des signalements, la
prise en charge et les décisions motivées. Elle affiche la cible, le motif, la
description, le point GPS et le nombre de preuves. L’API actuelle ne fournit pas
de lecture des preuves privées dans cette vue. Les QR chauffeur/véhicule sont
rendus en SVG à partir du jeton Ed25519 opaque, qui ne contient aucune donnée
personnelle en clair.

## Démonstration et limites

Après configuration des variables QR et démarrage de Compose, créer et valider
un véhicule et un chauffeur, créer leur affectation active, puis émettre leurs
QR avec un compte mairie. Un compte police peut les vérifier, enregistrer une
inspection, tirer le snapshot et pousser cette inspection ; un renvoi identique
retourne `DUPLICATE`, tandis qu’un même `client_id` avec contenu différent
retourne `CONFLICT`.

Le snapshot fournit `snapshot_at` et `max_age_seconds`, et une conformité absente
reste `null` (jamais `true`). Le client mobile doit refuser un cache dépassant
cette durée et afficher un résultat non conforme/inconnu hors ligne ; ce dépôt
ne contient pas le client mobile, donc cette règle locale et l’interface de
comparaison photo ne peuvent pas être validées ici. Aucun test CI distant n’a
été lancé.
