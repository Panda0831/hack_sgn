# Validation du module Notifications

## État

Le module est implémenté sur `feature/notifications`, créée depuis
`feature/analytics` pour conserver les dépendances déjà intégrées. Il stocke
Chaque notification enregistre son destinataire, type, message, référence,
horodatages de création/lecture et clé de déduplication. La migration
`notifications/0001_initial` crée le modèle, son unicité
`(recipient, deduplication_key)` et ses index de lecture.

## API

Toutes les routes sont réservées à un utilisateur authentifié et filtrent les
notifications par `request.user`.

- `GET /api/v1/notifications/?unread=true&page=1&page_size=20` : liste
  paginée ; `unread` est facultatif.
- `GET /api/v1/notifications/unread-count/` : nombre de notifications non lues.
- `POST /api/v1/notifications/{id}/read/` : marque comme lue ; opération
  idempotente et une notification d'un tiers retourne 404.
- `POST /api/v1/notifications/read-all/` : marque toutes les notifications
  non lues du compte courant ; renvoie `updated_count`.

Exemple :

```http
GET /api/v1/notifications/?unread=true&page=1&page_size=20
Authorization: Bearer <JWT>
```

Le schéma OpenAPI partagé contient les quatre routes et les réponses typées.

## Événements et rappels

Le récepteur Notifications écoute le dispatcher Core, qui émet ses événements
après le commit. Les événements métier pris en charge sont :

- `document.validated` / `document.rejected` : le destinataire du payload est
  comparé au propriétaire du document dérivé de Registry.
- `assignment.created` : les identifiants sont vérifiés sur l'affectation
  Registry ; propriétaire du véhicule et chauffeur reçoivent chacun une alerte.
- `inspection.created` : l'inspection et l'agent sont vérifiés dans Control ;
  les personnes liées au dossier sont notifiées, pas l'agent.
- `anomaly.detected` : payload attendu `{recipient_id, anomaly_type,
  reference_id}` ; le destinataire doit être un utilisateur municipal actif.
- `report.ready` : payload attendu `{recipient_id, report_id}` ; même
  vérification du rôle et de l'état actif.

Les clés d'événement dédupliquent par destinataire. Les rappels utilisent
l'interface Registry `get_expiring_documents` et ciblent J-30, J-7, J-1 et J0.
Celery Beat est configuré chaque jour à 07 h dans `Indian/Antananarivo` ;
les tâches réessaient au plus trois fois sur erreur de base de données.

Limite MVP : les événements sont publiés via `transaction.on_commit`, puis
placés dans le broker Celery, sans outbox durable. Une panne du broker au moment
de l'envoi est journalisée mais peut perdre cet événement ; les retries
bornés couvrent le traitement d'une tâche déjà mise en file. Les événements
`anomaly.detected` et `report.ready` sont consommés mais leurs producteurs ne
sont pas encore présents dans ce dépôt.

## Validation exécutée

Environnement : Docker Compose et PostgreSQL/PostGIS. Résultats finaux :

| Vérification | Résultat |
|---|---|
| `python manage.py check` | Réussi |
| `python manage.py makemigrations --check --dry-run` | Réussi, aucune dérive |
| `python manage.py migrate` | Réussi, aucune migration en attente |
| `pytest apps/notifications/test_api.py -q` | 14 tests réussis |
| `pytest` complet | 154 tests backend réussis |
| `ruff check .` | Réussi |
| `python manage.py spectacular --file /tmp/notifications-schema.yaml --validate` | Réussi, aucune erreur |
| `GET /api/v1/health/` | `status=ok`, `database=ok` |

Les tests ciblés couvrent l'isolation du destinataire, pagination et filtres,
lecture idempotente et lecture globale, routage/validation des événements,
rollback `on_commit`, déduplication des rappels, fuseau local et journalisation
d'une panne du broker.

## Démonstration

Créer un utilisateur propriétaire ou chauffeur et un document actif arrivant
à échéance dans 30, 7, 1 ou 0 jour. Exécuter
`apps.notifications.tasks.send_daily_expiry_reminders` via Celery ; consulter
`/notifications/`, le compteur non lu, puis tester lecture individuelle et
globale. Créer ensuite une affectation ou une inspection pour observer la
notification émise après commit, sous réserve que le worker Celery soit actif.

Aucune CI distante ni livraison Push/SMS n'a été exécutée.
