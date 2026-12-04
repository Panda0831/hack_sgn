# Validation du module AI Agents

## État et migration

Le module est implémenté sur `feature/ai_agents`. La migration
`ai_agents.0001_initial` crée `AgentRun` et ses index pour l'historique privé
par auteur et le suivi des états. Elle a été appliquée sur la base de travail ;
la suite pytest valide aussi la création d'une base de test neuve et l'application
de ses migrations.

La clé Gemini est lue uniquement depuis `GEMINI_KEY` ; le modèle est configurable
avec `GEMINI_MODEL` (valeur par défaut `gemini-2.5-flash`). Aucun secret n'est
inclus dans le dépôt. Une clé ou un modèle absent, une panne, un quota épuisé ou
une réponse structurée invalide ne produisent pas de réponse de remplacement :
l'API renvoie une erreur normalisée 503 et conserve l'échec dans l'historique.

## API

Les six opérations POST ci-dessous sont réservées aux rôles mairie, décideur et
admin, et créent une exécution d'agent. Les routes n'acceptent pas de méthodes
implicites d'écriture supplémentaires.

| Route | Corps d'entrée | Réponse |
|---|---|---|
| `POST /api/v1/ai/chat/` | `question` | `200`, MobiAssistant |
| `POST /api/v1/ai/verify/` | `document_id` | `200`, MobiVerify |
| `POST /api/v1/ai/fraud/` | `reference_id` | `200`, MobiFraud |
| `POST /api/v1/ai/mobility/` | `from`, `to`, `zone` facultatif | `200`, MobiPulse |
| `POST /api/v1/ai/advice/` | `proposed_quota` | `200`, MobiAdvisor |
| `POST /api/v1/ai/report/` | `question`, `from`, `to` | `202`, rapport en file |
| `GET /api/v1/ai/history/` | `page`, `page_size` facultatifs | `200`, liste paginée de l'auteur |
| `GET /api/v1/ai/history/<uuid>/` | — | `200` pour l'auteur, sinon `404` |

Les POST renvoient un objet `AgentRun` avec `id`, `agent`, `status`, `answer`,
`sources`, `limitations` et `created_at`. Les rapports passent par les états
`QUEUED`, `RUNNING`, `SUCCEEDED` et `FAILED`. Les erreurs de validation,
d'authentification, de permissions, d'absence de ressource et de dépendance
utilisent les réponses normalisées Core (`400`, `401`, `403`, `404`, `503`).
Le schéma [OpenAPI](../../backend/contracts/openapi.yaml) contient ces huit
routes et leurs corps de requête.

Exemple d'appel Assistant :

```http
POST /api/v1/ai/chat/
Authorization: Bearer <JWT_MAIRIE>
Content-Type: application/json

{"question":"Combien de véhicules actifs ?"}
```

Exemple de mise en file d'un rapport :

```http
POST /api/v1/ai/report/
Authorization: Bearer <JWT_DECIDEUR>
Content-Type: application/json

{"question":"Résume la mobilité.","from":"2026-12-01","to":"2026-12-03"}
```

La réponse `202` contient l'identifiant et l'état `QUEUED`. Consulter ensuite
`GET /api/v1/ai/history/<uuid>/` pour suivre l'exécution et lire le rapport.

## Interfaces et garde-fous

`services.prepare_agent` prépare les données métier et les limites,
`services.generate_output` valide la sortie structurée, et
`services.run_synchronous_agent` persiste les exécutions synchrones.
`services.queue_report` et `tasks.generate_report` gèrent la file Celery et
les transitions des rapports. Un succès publie l'événement `report.ready`
après la transaction, consommé par Notifications. `selectors.runs_for` et
`selectors.run_for` filtrent l'historique par auteur.

`tools.execute_tool` n'expose que les statistiques du parc, les échéances,
les anomalies agrégées, les comptages observés, la simulation arithmétique de
quota, les métadonnées de document et les preuves de doublons. Les arguments
sont validés par outil, les déclarations Gemini sont allowlistées, et aucun
outil ne modifie les données. Les réponses et prompts sont bornés par un budget
d'appels, de temps, de tokens et de retries. Verify ne lit pas le fichier
téléversé ; Fraud présente les doublons comme des indices, pas comme une fraude
établie.

## Validation exécutée

Environnement : Docker Compose, backend reconstruit, PostgreSQL/PostGIS et
services Celery.

| Vérification | Résultat |
|---|---|
| `python manage.py check` | Réussi, aucun problème signalé |
| `python manage.py makemigrations --check --dry-run` | Réussi, aucune dérive |
| `python manage.py migrate --check` | Réussi, aucune migration en attente |
| `pytest apps/ai_agents/test_api.py -q` | 17 tests réussis |
| `pytest -q` | 171 tests backend réussis |
| `ruff check .` | Réussi |
| `python manage.py spectacular --file /tmp/ai-agents-schema-final.yaml --validate --fail-on-warn` | Réussi |
| Comparaison de l'export runtime à `contracts/openapi.yaml` | Identiques |
| `GET /api/v1/health/` | `status=ok`, `database=ok` |

Les tests ciblés couvrent les outils SDK mockés, le refus d'outils inconnus ou
d'arguments invalides, les données d'entrée hostiles, la non-mutation, les
réponses structurées invalides, les quotas et timeouts, la panne sans clé,
les permissions, l'historique privé, les dates `from`/`to`, la mise en file,
les transitions/retries des rapports et l'émission de `report.ready`.
Le test de suite complète utilise sa propre base PostgreSQL/PostGIS.

## Démonstration et limites

Configurer `GEMINI_KEY` et `GEMINI_MODEL` dans l'environnement local ignoré,
puis lancer `docker compose up -d --build backend worker beat`. Avec un JWT
mairie, décideur ou admin, appeler `/api/v1/ai/chat/`. Pour la démonstration
asynchrone, poster un rapport puis consulter son historique jusqu'à `SUCCEEDED`.
Les outils ne retournent que des agrégats ou métadonnées autorisées ; les
comptages Mobility sont des observations et ne constituent pas une prévision.

Les tests utilisent un SDK Gemini mocké ; aucun appel à un service Gemini réel
ni test CI distant n'a été exécuté. Le rapport dépend de Celery et des agrégats
Analytics disponibles pour sa période. Le travail n'est ni commité ni poussé.
