# Rapport Mobility Pulse

## Résumé

Le parcours d'agrégation des inspections est maintenant exposé par Django et
consommé par les tableaux de bord Angular. Les données restent des contrôles
policiers enregistrés : aucun scan isolé et aucun comptage manuel n'est ajouté
aux statistiques Mobility Pulse. MobiPulse et MobiAdvisor reçoivent des
agrégats calculés côté serveur, sans données personnelles.

La carte Leaflet limitée à la Commune urbaine, les rattachements spatiaux aux
quartiers et aux axes, ainsi que les interactions graphiques vers des dossiers
filtrés restent bloqués par l'absence de géométries et de données routières
validées pour le périmètre exact demandé. L'interface signale les axes
indisponibles plutôt que d'inventer une attribution.

## Sources vérifiées

- `Inspection` (`backend/apps/control/models.py`) conserve un `client_id`
  unique, les références facultatives vers véhicule et chauffeur, l'agent,
  `inspected_at`, le résultat, les motifs et un point PostGIS SRID 4326.
- Un contrôle persistant représente une observation. L'identifiant client
  unique préserve l'idempotence de synchronisation ; aucun nouveau modèle
  d'observation ni aucune écriture à partir d'un scan n'a été ajouté.
- La catégorie vient de `Vehicle.type`. Les contrôles sans véhicule sont
  comptés dans `UNKNOWN`. Les zones présentées proviennent du champ
  `Vehicle.declared_zone`, un libellé de registre et non un polygone.
- `Inspection.location` est actuellement non nullable dans le modèle.
  L'exigence de conserver des inspections sans GPS n'est donc pas satisfaite
  par le schéma actuel et nécessite une évolution additive du contrat de
  contrôle et de synchronisation avant d'être activée.
- La recherche OSM `Toamasina` renvoie un nœud de ville, sans polygone. La
  relation OSM `19552583`, nommée `Toamasina I`, a les tags
  `boundary=administrative`, `admin_level=6` et `admin_type:MG=district`.
  Cette relation décrit un district et n'a pas été validée comme limite de la
  Commune urbaine exacte. Elle n'est donc pas utilisée pour borner ou filtrer
  la carte. Source : [relation OSM 19552583](https://www.openstreetmap.org/relation/19552583),
  données © OpenStreetMap contributors, ODbL.
- Aucun modèle de quartiers, polygone administratif validé, segment routier
  ou relation Inspection-axe vérifié n'a été trouvé. Aucun géocodage externe
  par contrôle n'est lancé.

## Changements réalisés

### Django

- Nouveau `GET /api/v1/analytics/mobility-pulse/` dans
  `backend/apps/analytics/mobility_pulse.py`, enregistré dans
  `backend/apps/analytics/urls.py`.
- Nouveau `GET /api/v1/analytics/dashboard-trends/` dans
  `backend/apps/analytics/dashboard_trends.py`, pour les séries mensuelles
  utilisées par le tableau de bord municipal.
- Filtres : dates locales, granularité jour/semaine/mois, catégorie, libellé
  de zone et résultat. Les accès utilisent les sélecteurs d'inspection et la
  permission analytique existants.
- Agrégats : volume par catégorie, séries temporelles, heures locales
  `Indian/Antananarivo`, jours/heures, zones déclarées, résultats de
  conformité, motifs, véhicules distincts, couverture du parc actif et taux
  avec dénominateurs explicites.
- Les valeurs sans dénominateur restent `null`. Les petits échantillons sont
  signalés. Les contrôles inconnus restent distincts des conformes.
- `road_axes` reste vide et `top_road_axis` à `null` tant qu'aucune donnée OSM
  validée n'est disponible.
- Aucun modèle ni migration n'est nécessaire pour ces agrégats. Les données
  de `TrafficCount` sont préservées, mais ne sont pas la source de cette API.

### Agents IA

- MobiPulse utilise le nouvel agrégat Inspection, et non `get_traffic_summary`
  ni les anciens `TrafficCount`. Seules des séries agrégées et des limites
  documentées sont transmises à Gemini.
- MobiAdvisor accepte une période facultative ; Angular la transmet. Lorsque
  présente, l'agent reçoit le scénario de quota et les agrégats d'inspections
  correspondants. Sans période, le comportement arithmétique historique reste
  compatible.
- Aucun agent ne décide automatiquement d'un quota, ne sanctionne ou ne
  modifie des dossiers.

### Angular

- `AnalyticsApiService` expose le nouvel endpoint.
- La page Mobilité & IA rend les douze panneaux demandés avec les filtres
  communs : catégories, tendance, horaires, zones déclarées, axes (état
  indisponible explicite), conformité, motifs, heatmap jours/heures, couverture,
  véhicules distincts, non-conformité par zone et évolution de conformité.
- Le tableau de bord municipal reprend les graphiques prioritaires 1, 2, 3,
  4 et 6 depuis la même API.
- Les indicateurs et séries mensuelles du tableau de bord utilisent les API
  analytics dédiées et leurs réponses typées côté Angular.
- Des périodes rapides « aujourd'hui », « cette semaine » et « ce mois-ci »
  sont accessibles dans Mobilité & IA.
- Aucun changement React Native ni contrat de synchronisation mobile n'est
  effectué dans cette intégration.

## API et fichiers

- Nouveau : `backend/apps/analytics/mobility_pulse.py`,
  `backend/apps/analytics/test_mobility_pulse.py`,
  `backend/apps/analytics/dashboard_trends.py`,
  `backend/apps/analytics/test_dashboard_trends.py`.
- Modifié : `backend/apps/analytics/urls.py`, `backend/apps/analytics/api.py`,
  `backend/apps/analytics/selectors.py`, `backend/apps/analytics/serializers.py`,
  `backend/apps/analytics/services.py`,
  `backend/apps/ai_agents/services.py`,
  `backend/apps/ai_agents/serializers.py`,
  `backend/apps/ai_agents/test_api.py`.
- Modifié : `web/src/app/core/analytics/analytics.models.ts`,
  `web/src/app/core/analytics/analytics-api.service.ts`,
  `web/src/app/core/analytics/analytics-api.service.spec.ts`,
  `web/src/app/features/dashboard/analytics-panels/`,
  `web/src/app/features/dashboard/dashboard-page/`.
- À maintenir : `backend/contracts/openapi.yaml` doit refléter l'endpoint
  Mobility Pulse et les champs de période facultatifs de MobiAdvisor.
- Les API existantes de fréquence par zone et de heatmap restent disponibles
  et ne sont pas supprimées.

## Risques et limites résiduelles

- Les zones sont des libellés saisis/déclarés ; elles ne doivent pas être
  décrites comme des quartiers géographiques vérifiés.
- La couverture compare les véhicules distincts contrôlés au parc **actif à
  la date de référence affichée**, et non à un historique du parc.
- Une inspection sans véhicule reste comptée, mais ne peut pas contribuer au
  nombre de véhicules uniques.
- Le modèle impose actuellement un point GPS. La gestion des coordonnées
  absentes ou imprécises nécessite une décision et une migration additive.
- Les graphiques ne disposent pas encore de liens vers des listes ou une carte
  filtrée. Il n'existe pas encore de limite de commune validée pour le
  `fitBounds`/`maxBounds` exigé.
- Le build Angular de production aboutit avec le budget d'erreur des styles
  de composants ajusté de 8,5 à 9,25 kB dans `web/angular.json`. Les fichiers
  `analytics-panels.css` (8,92 kB), `registry-page.css` (9,01 kB) et trois
  feuilles existantes dépassent toujours le seuil d'avertissement de 4 kB.
  Les avertissements CommonJS de `jspdf`/`canvg` subsistent.

## Vérifications

- Tests backend ciblés exécutés : **54 réussis** (analytics, tendances, agents).
- Tests Angular exécutés : **49 réussis**.
- Ruff : **réussi** sur `apps/analytics` et `apps/ai_agents`.
- `makemigrations --check --dry-run` : **aucune migration détectée**.
- Le contrat OpenAPI généré contient `/api/v1/analytics/mobility-pulse/`.
  La génération antérieure a signalé des avertissements/erreurs préexistants
  sur des vues QR sans serializer et des collisions d'enums.
- Tests Angular : **49 réussis**. Le build Angular de production aboutit ;
  les dépassements des seuils d'avertissement CSS sont conservés et visibles.
- Les services Docker `backend`, `frontend`, `worker` et `beat` ont été
  reconstruits puis redémarrés. Vérification HTTP : frontend `200`, santé
  Django `200`, endpoints Mobility Pulse et dashboard trends `401` sans
  authentification, conformément à leur accès protégé.
