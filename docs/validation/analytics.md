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

La heatmap de source `inspections` lit la table créée par la migration
`control.0001_initial`. Appliquer les migrations Django de l'environnement avant
d'utiliser l'Observatoire ; sans cette table, l'endpoint de heatmap renvoie une
erreur interne, même si les indicateurs du parc et les comptages fonctionnent.

- `GET /api/v1/analytics/overview/?from=YYYY-MM-DD&to=YYYY-MM-DD&zone=...`
  renvoie les véhicules actifs créés pendant la période et répartit leur
  conformité entre conforme, non conforme et inconnue. La conformité est
  évaluée à la date de la requête ; la période ne reconstitue pas un état passé.
- `GET /api/v1/analytics/heatmap/?from=...&to=...&source=inspections` ou
  `source=traffic_counts` renvoie une FeatureCollection distincte par source.
  Les positions proches sont agrégées par cellule GPS d’environ 100 m.
  `properties` contient `count`, `tuk_tuk`, `cyclo_pousse` et `unknown`. Une
  inspection vaut un véhicule contrôlé; une cellule de comptage additionne les
  tuk-tuk et cyclo-pousses. Ces valeurs ne représentent pas un débit exhaustif.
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

### Contrat dashboard Angular (sprint 2 h)

Période de démonstration recommandée : `from=2026-12-01&to=2026-12-04`.

Règles d'appel pour `AnalyticsApiService` :

- L'API accepte les rôles `MUNICIPAL_AGENT`, `DECISION_MAKER` et `ADMIN` ; elle
  refuse `POLICE`, `OWNER` et `DRIVER` (`403`) et une requête sans JWT (`401`).
- L'application Angular reste exclusivement réservée à `ADMIN` : ses routes sont
  protégées par `adminGuard`. Les autres rôles autorisés par l'API n'obtiennent
  pas d'interface Angular.
- `from` et `to` sont obligatoires au format `YYYY-MM-DD` (`to >= from`).
- `zone` est facultatif sur `/analytics/overview/` et `/analytics/traffic/`
  uniquement. Le client Angular retire les espaces de début/fin et omet le
  paramètre lorsqu'il est vide.
- `/analytics/anomalies/` accepte `from`, `to` et `page` (`>= 1`) ; tout autre
  paramètre comme `zone` renvoie `400`.
- Sur `/analytics/overview/`, `active_vehicles` représente déjà les véhicules actifs
  créés sur la période ; les quatre compteurs retournés sont `active_vehicles`,
  `compliant`, `non_compliant` et `unknown`.

Le panneau `AnalyticsPanels` se trouve dans
`web/src/app/features/dashboard/analytics-panels/` et est accessible depuis
l'entrée « Analyses » de la navigation admin (`/analyses`). La route est enfant
du shell protégé par `adminGuard`. Le panneau charge overview et trafic avec
la zone facultative, puis la heatmap avec une source obligatoire
(`inspections` ou `traffic_counts`).
`getAnomalies` n'envoie que la période et `page=1`, jamais `zone`.

La réponse heatmap contient des points GeoJSON : `coordinates` suit l'ordre
`[longitude, latitude]` et `properties` répartit les observations en total,
tuk-tuk, cyclo-pousse et catégorie inconnue. Dans l'onglet « Carte & zones », le
web charge l'extrait de voirie OSM de Toamasina, intégré à l'application web
(`web/src/assets/data/toamasina-roads.json`), et rapproche chaque cellule du
segment routier le plus proche à 90 m maximum. Les contrôles sont attribués à une
seule route; les couleurs montrent le volume relatif de contrôles, pas un débit
de circulation exhaustif. Le rapprochement se fait dans le navigateur : aucune
coordonnée de contrôle n'est envoyée à OpenStreetMap.

L'extrait OSM est un instantané au 2026-12-05, simplifié à environ 6 m, sous
ODbL 1.0. L'interface affiche l'attribution © OpenStreetMap contributors et
renvoie vers la licence. Le fichier `web/src/assets/data/NOTICE.txt` précise sa
provenance. Les zones ne sont pas un filtre heatmap, car le contrat de cet
endpoint ne propose pas `zone`.

`simulateQuota(proposedQuota)` poste un entier positif ou nul dans le corps
`{"proposed_quota": 15}`. Le résultat fournit `current_active`,
`proposed_quota`, `difference` (`proposed_quota - current_active`) et les
limitations. Il s'agit d'une comparaison arithmétique qui ne modifie pas le parc.

Le bouton d’export d’Analytics télécharge un CSV UTF-8 avec BOM, séparateur
point-virgule, les indicateurs effectivement chargés et les points heatmap
([latitude, longitude] dans leurs colonnes dédiées), avec la période et la zone
actives. Les anciennes réponses sont effacées au changement de filtre pour éviter
d’exporter des chiffres d’une période précédente. Les cellules textuelles
commençant par un préfixe de formule sont neutralisées avant l’ouverture dans un
tableur.

Réponse `GET /api/v1/analytics/overview/?from=2026-12-01&to=2026-12-04` (`200`) :

```json
{
  "period": { "from": "2026-12-01", "to": "2026-12-04" },
  "limitations": [
    "Statuts calculés à la date de la requête.",
    "La période filtre la date de création des véhicules, pas un état historique.",
    "La conformité inconnue n'est pas assimilée à conforme.",
    "La zone des véhicules provient du libellé déclaré au registre."
  ],
  "active_vehicles": 12,
  "compliant": 8,
  "non_compliant": 2,
  "unknown": 2
}
```

Réponse `GET /api/v1/analytics/anomalies/?from=2026-12-01&to=2026-12-04&page=1` (`200`) :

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

État vide `GET /api/v1/analytics/anomalies/` (`200`) :

```json
{
  "count": 0,
  "next": null,
  "previous": null,
  "results": []
}
```

Réponse `GET /api/v1/analytics/traffic/?from=2026-12-01&to=2026-12-04` (`200`) :

```json
{
  "period": { "from": "2026-12-01", "to": "2026-12-04" },
  "limitations": [
    "Observations partielles.",
    "Totaux limités aux minutes observées ; aucune extrapolation n'est calculée.",
    "La zone est l'identifiant déclaré lors du comptage, sans découpage par polygone."
  ],
  "observations": 2,
  "tuk_count": 5,
  "cyclo_count": 4,
  "observed_minutes": 15
}
```

Erreurs attendues (`400`, `401`, `403`) :

```json
{
  "code": "VALIDATION_ERROR",
  "message": "Données invalides",
  "details": {
    "to": ["La date de fin doit être postérieure ou égale à la date de début."]
  }
}
```

```json
{
  "code": "PERMISSION_DENIED",
  "message": "Accès refusé",
  "details": {}
}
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

| Vérification                                                                | Résultat                                            |
| --------------------------------------------------------------------------- | --------------------------------------------------- |
| `python manage.py check`                                                    | Réussi                                              |
| `python manage.py makemigrations --check --dry-run`                         | Réussi, aucune dérive                               |
| `python manage.py migrate`                                                  | Réussi, aucune migration en attente                 |
| `pytest`                                                                    | 140 tests backend réussis                           |
| `pytest apps/analytics/test_api.py apps/mobility/test_api.py -q`            | 34 tests réussis, avec assertion de non-mutation    |
| `ruff check .`                                                              | Réussi                                              |
| `python manage.py spectacular --file /tmp/analytics-schema.yaml --validate` | Réussi ; artifact partagé comparé au schéma runtime |
| `GET /api/v1/health/`                                                       | `status=ok`, `database=ok`                          |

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
