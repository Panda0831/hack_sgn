# Validation du module Analytics

## État

Le module Analytics est implémenté sur `feature/analytics`, à partir de
`feature/mobility` pour conserver les dépendances Registry, Control et Mobility.
Analytics n'ajoute pas de modèle ni de migration : ses lectures passent par les
interfaces métier des modules dépendants. L'identifiant textuel facultatif
`zone` ajouté à Mobility pour filtrer les comptages est créé par
`mobility/0002_trafficcount_zone_and_more.py`.

## API et calculs

Toutes les routes Analytics exigent une authentification et sont réservées à la
mairie, au décideur et à l'administrateur.

- `GET /api/v1/analytics/overview/?from=YYYY-MM-DD&to=YYYY-MM-DD&zone=...`
  renvoie les véhicules actifs créés pendant la période et répartit leur
  conformité entre conforme, non conforme et inconnue. La conformité est
  évaluée à la date de la requête ; la période ne reconstitue pas un état passé.
- `GET /api/v1/analytics/heatmap/?from=...&to=...&source=inspections` ou
  `source=traffic_counts` renvoie une FeatureCollection distincte par source.
  Une inspection vaut une observation ; une cellule de comptage additionne les
  tuk-tuk et cyclo-pousses aux coordonnées identiques.
- `GET /api/v1/analytics/anomalies/?from=...&to=...&page=1` renvoie une liste
  paginée d'anomalies suspectées : immatriculations/documents dupliqués,
  affectations qui se chevauchent et relèves signalées comme chevauchantes.
  Leurs identifiants sont déterministes ; aucune anomalie n'est présentée comme
  une fraude certaine.
- `GET /api/v1/analytics/traffic/?from=...&to=...&zone=...` utilise
  `aggregate_traffic_counts` de Mobility et retourne observations, totaux et
  minutes observées. Aucune extrapolation n'est calculée.
- `POST /api/v1/analytics/simulation/` accepte `proposed_quota` entier positif
  ou nul et retourne l'écart arithmétique avec le parc actif, sans mutation.

Les dates `from` et `to` sont des jours UTC inclusifs. Les sélecteurs convertissent
la borne supérieure en intervalle semi-ouvert pour inclure toute la journée
`to`. La zone Mobility est une étiquette textuelle déclarée au comptage,
normalisée sans distinction de casse ; elle n'est pas inférée des coordonnées
et ne s'appuie pas sur un référentiel de polygones.

Exemple overview :

```http
GET /api/v1/analytics/overview/?from=2026-12-01&to=2026-12-03&zone=centre
Authorization: Bearer <JWT_MAIRIE>
```

Exemple de scénario :

```http
POST /api/v1/analytics/simulation/
Authorization: Bearer <JWT_DECIDEUR>
Content-Type: application/json

{"proposed_quota":15}
```

## Interfaces et fichiers

Les points d'entrée métier sont `get_overview`, `get_heatmap`,
`get_anomalies`, `get_traffic_summary` et `simulate_quota` dans
`apps.analytics.services`. Les sélecteurs Analytics utilisent les interfaces
Registry (`vehicles_for`, `find_duplicate_records`,
`get_compliance_status`), Control (`inspections_for`) et Mobility
(`aggregate_traffic_counts`). Les vues, serializers et permissions se trouvent
dans `apps.analytics.api`, `serializers.py` et `permissions.py`.

## Validation exécutée

Environnement : Docker Compose et PostgreSQL/PostGIS ; image backend reconstruite
après les modifications. Résultats finaux :

| Vérification | Résultat |
|---|---|
| `python manage.py check` | Réussi |
| `python manage.py makemigrations --check --dry-run` | Réussi, aucune dérive |
| `python manage.py migrate` | Réussi, aucune migration en attente |
| `pytest` | 140 tests backend réussis |
| `pytest apps/analytics/test_api.py apps/mobility/test_api.py -q` | 34 tests réussis, avec assertion de non-mutation |
| `ruff check .` | Réussi |
| `python manage.py spectacular --file /tmp/analytics-schema.yaml --validate` | Réussi ; artifact partagé comparé au schéma runtime |
| `GET /api/v1/health/` | `status=ok`, `database=ok` |

Les tests Analytics couvrent les calculs exacts, données vides, bornes de dates,
zones, coordonnées, types de source séparés, pagination, permissions, quotas
négatifs ou nuls et absence de mutation. Les tests Mobility couvrent le champ
`zone` facultatif et son agrégation. Le schéma OpenAPI partagé contient les
cinq routes Analytics.

## Démonstration et limites

Créer des données via Accounts, Registry, Control et Mobility, puis appeler
`/analytics/overview/` et `/analytics/heatmap/` avec un JWT municipal,
décideur ou admin. Poster des comptages Mobility avec une `zone` facultative,
puis consulter `/analytics/traffic/` avec cette même zone. Utiliser
`/analytics/anomalies/` pour consulter les cas suspects et
`/analytics/simulation/` pour comparer un quota sans modifier les données.

Les observations peuvent être partielles. Le parc et la conformité ne sont pas
des instantanés historiques ; les cartes agrègent uniquement les coordonnées
exactement identiques ; les zones ne sont pas des géofences ; le débit reste
limité aux minutes observées. Aucune extrapolation, saturation certaine ou
prévision n'est produite.

Aucune CI distante n'a été exécutée.
