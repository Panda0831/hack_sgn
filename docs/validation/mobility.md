# Validation du module Mobility

## État

Le module Mobility est implémenté sur `feature/mobility`, créée depuis
`feature/control` car `develop` ne contient pas encore ses dépendances.
Les modèles s'appuient sur les rôles Accounts et l'affectation publique de
Registry ; aucun modèle concurrent n'a été ajouté à ces modules.

La migration `mobility/0001_initial` crée `Shift` et `TrafficCount`, avec
contraintes temporelles et numériques, index de lecture et point PostGIS SRID
4326. La migration additive `mobility/0002_trafficcount_zone_and_more` ajoute
l'identifiant textuel facultatif `zone` et son index pour les agrégations
Analytics. Ces migrations dépendent de `registry/0002_secure_registry_updates`
et du modèle utilisateur configuré.

## API et interfaces

- `POST /api/v1/shifts/start/` — chauffeur assigné ou propriétaire du véhicule ;
  valide l'affectation active et renvoie la relève créée (201).
- `POST /api/v1/shifts/end/` — même périmètre objet ; refuse une fin antérieure
  au début ou une relève déjà terminée (200).
- `GET /api/v1/shifts/` — liste paginée filtrée pour le chauffeur, le propriétaire
  concerné ou la mairie.
- `POST /api/v1/traffic-counts/` — police ou agent municipal ; durée 5/10/15,
  nombres entiers non négatifs, point GeoJSON valide et identifiant `zone`
  optionnel (201).
- `GET /api/v1/traffic-counts/` — liste paginée pour police, mairie et décideur.

Les services métier publics sont `start_shift`, `end_shift`,
`create_traffic_count` et `aggregate_traffic_counts`. Cette dernière agrège
uniquement Mobility Pulse (nombre d'observations, durée, tuk-tuk et cyclo-pousse)
et accepte les bornes temporelles `started_from` / `started_before` ; elle ne
confond pas comptages et inspections. Les départs/arrêts restent facultatifs :
aucune sanction ni absence artificiellement créée.

Les chevauchements sont signalés sans bloquer la déclaration. Des verrous
transactionnels sur le chauffeur puis le véhicule sérialisent les créations
concurrentes, y compris entre affectations distinctes partageant l'un de ces
objets. Les lectures sont filtrées par propriétaire/chauffeur ; l'agent de
comptage est toujours dérivé du JWT, jamais du payload.

Exemple de départ de relève :

```http
POST /api/v1/shifts/start/
Authorization: Bearer <JWT_CHAUFFEUR>
Content-Type: application/json

{"assignment_id":"<UUID_AFFECTATION>","started_at":"2026-12-04T07:00:00Z"}
```

Exemple Mobility Pulse :

```http
POST /api/v1/traffic-counts/
Authorization: Bearer <JWT_POLICE>
Content-Type: application/json

{
  "started_at":"2026-12-04T07:00:00Z",
  "duration_minutes":5,
  "tuk_count":12,
  "cyclo_count":8,
  "zone":"centre",
  "location":{"type":"Point","coordinates":[49.4,-18.15]}
}
```

`zone` est un identifiant textuel déclaré par le collecteur, normalisé sans
différencier la casse et renvoyé dans les réponses. Les anciennes requêtes sans
zone restent acceptées ; aucune zone n'est inférée à partir des coordonnées.

Les erreurs suivent le format Core : validation 400, authentification 401,
permissions 403, ressource hors périmètre 404 et affectation/rejeu incompatible
409. Le schéma OpenAPI partagé contient les cinq opérations.

## Validation exécutée

Environnement : Docker Compose et PostgreSQL/PostGIS.

| Vérification | Résultat |
|---|---|
| `python manage.py check` | Réussi |
| `python manage.py makemigrations --check --dry-run` | Réussi, aucune dérive |
| `python manage.py migrate` | Réussi, aucune migration en attente |
| `python manage.py showmigrations mobility` | `0001_initial` et `0002_trafficcount_zone_and_more` appliquées |
| `pytest apps/analytics/test_api.py apps/mobility/test_api.py -q` | 34 tests réussis |
| `pytest` | 140 tests backend réussis |
| `ruff check .` | Réussi |
| `python manage.py spectacular --file /tmp/schema.yaml --validate` | Réussi |
| `GET /api/v1/health/` | `status=ok`, `database=ok` |

Les cas couverts incluent droits par rôle et objet, affectation future/invalide,
relevé facultatif, chevauchement simple et concurrent, fin avant début, double
clôture, durées et coordonnées invalides, valeurs négatives, réponses paginées,
données vides et agrégation temporelle distincte des inspections. La suite
complète applique également les migrations sur sa base de test PostGIS.

## Démonstration

Créer via Accounts et Registry un propriétaire, un chauffeur, un véhicule actif
et une affectation active. Authentifié comme chauffeur ou propriétaire, appeler
`/shifts/start/`, puis `/shifts/end/` et `/shifts/`. Un départ qui chevauche une
relève existante reste accepté avec `overlap_detected=true`. Authentifié comme
police ou agent municipal, poster un Mobility Pulse puis le relire via
`/traffic-counts/`. Les agrégats sont consommables depuis
`apps.mobility.services.aggregate_traffic_counts`.

Aucune CI distante ni charge de concurrence prolongée n'a été exécutée.
