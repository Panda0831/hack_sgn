# Recette du module Core de Mobi’501

## Périmètre et intégration

Le point de départ est le commit `17426a9` du site Django. Le dépôt distant exposait `main` et aucune branche `develop`, `feature/core` ou `feature/accounts`. Les branches locales `develop` et `feature/core` ont été créées à partir de ce commit. Le code Django se trouve sous `backend/`. Les liens à la racine conservent les anciens points d’entrée. Les pages, projets et formulaires existants utilisent le même serveur que l’API.

| Interface | Comportement |
| --- | --- |
| `GET /api/v1/health/` | Public, sans corps. Interroge la base avec `PostGIS_Version()`. HTTP 200 avec `{"status":"ok","database":"ok"}` ou 503 avec l’erreur standard. |
| `GET /api/v1/schema/` | Schéma JSON OpenAPI 3.0.3. Jeton Bearer d’un compte actif avec `is_staff`, ou session Django de l’équipe. HTTP 401 pour un anonyme ou un jeton expiré, 403 pour un compte ordinaire. |
| `GET /api/docs/` | Swagger HTML pour la même équipe. Les ressources Swagger sont servies localement. |
| `apps.core.errors` | DRF utilise `api_exception_handler`. Les erreurs exposent `code`, `message` et `details`. Les services peuvent lever `Conflict` (409) ou `DependencyUnavailable` (503). |
| `apps.core.pagination.StandardPagination` | Listes DRF par pages de 20, maximum 100 avec `page_size`. La clé primaire départage les lignes de même rang. |
| `apps.core.events.publish_event(type, *, payload, using="default")` | Retourne un UUID. Le signal `domain_event` transmet `event_id`, `event_type`, `occurred_at` UTC et une copie du contenu après commit sur la connexion indiquée. Un rollback annule la publication. |
| Modules métier | Les AppConfig et les points de montage sous `/api/v1/` sont prêts pour Accounts, Registry, Control, Mobility, Analytics, Notifications et AI Agents. Leurs opérations seront ajoutées par les prompts correspondants. |

Le modèle initial `accounts.User`, autorisé pour débloquer Core, possède une clé primaire UUID et un e-mail obligatoire et unique sans distinction de casse. La connexion du site Django conserve le nom d’utilisateur. La migration ajoutée est `backend/apps/accounts/migrations/0001_initial.py`. La migration de projet existante dépendait déjà de `settings.AUTH_USER_MODEL`. Core ne crée aucune table propre. Django, SimpleJWT et les applications installées appliquent également leurs migrations fournies.

Le mécanisme d’événements du MVP s’exécute en mémoire après commit. Une interruption du processus entre le commit et la réception peut perdre l’événement. Un traitement nécessitant une livraison durable devra enregistrer l’événement dans une outbox au sein de la transaction métier et prévoir la reprise et la déduplication.

## Démonstration

Depuis la racine du dépôt, préparer le fichier `.env` décrit dans le README, puis lancer les commandes suivantes. La pile de développement écoute sur l’interface de boucle locale. Les ports par défaut sont 8000 et 4200, ajustables avec `BACKEND_PORT` et `FRONTEND_PORT`.

```bash
docker compose up -d --build --wait
docker compose exec backend python manage.py migrate --noinput
docker compose exec backend python manage.py loaddata core_demo
curl -i http://localhost:8000/api/v1/health/
curl -i http://localhost:4200/api/v1/health/
curl -i http://localhost:8000/api/v1/schema/
```

Les deux sondes doivent retourner le même objet JSON. Ouvrir la page Angular sur le port 4200 pour voir le résultat via le proxy. La troisième requête illustre le refus anonyme. Pour consulter Swagger, créer un compte d’équipe avec `docker compose exec backend python manage.py createsuperuser`, ouvrir une session sur `/admin/` puis visiter `/api/docs/` dans le même navigateur. Un client disposant d’un JWT d’équipe peut aussi télécharger le schéma.

```bash
curl -H "Authorization: Bearer ${ACCESS_TOKEN}" \
     -H 'Accept: application/json' http://localhost:8000/api/v1/schema/
```

La fixture `core_demo` contient un seul compte inactif, fictif et sans mot de passe utilisable. Son UUID est fixe pour contrôler le résultat après redémarrage. Les volumes nommés conservent les données PostGIS, Redis, le média privé et l’état du planificateur.

## Fichiers de référence

| Fichiers | Usage |
| --- | --- |
| `backend/apps/core/` | Vues DRF, pagination, erreurs, événements, fixture, tests et routes |
| `backend/config/`, `backend/requirements.txt` | Réglages GeoDjango, JWT, CORS, timezone, Celery et dépendances |
| `backend/apps/accounts/`, `backend/apps/projects/models.py` | Première migration utilisateur et lien de propriété |
| `docker-compose.yml`, `.env.example`, Dockerfiles | Six services, variables requises, contrôles de santé et volumes |
| `frontend/` | Client Angular de vérification de disponibilité et proxy `/api/**` |
| `pyproject.toml`, `.github/workflows/ci.yml` | Configuration de pytest et Ruff, recette automatisée sans clé Gemini |

La recette cible un démarrage sur base PostGIS neuve puis la réouverture de cette même base. La conversion d’une ancienne base du template contenant des identifiants utilisateurs entiers nécessiterait une migration de données spécifique.

## Résultats observés le 3 décembre 2026

La recette locale utilise le projet Compose `mobi501-core-validation`, le port 18051 pour Django et le port 14251 pour Angular. Son fichier `.env` local est ignoré par Git. Les sorties suivantes proviennent du serveur et des conteneurs de cette recette.

| Vérification | Observation |
| --- | --- |
| Démarrage depuis des volumes neufs | Les six services ont atteint l’état `healthy`. |
| `python manage.py migrate --noinput` | Les migrations Django, Accounts, Projects et SimpleJWT ont été appliquées avec succès. |
| `pytest` sur base PostGIS de test neuve | 26 tests réussis, dont les 11 tests du site d’origine. |
| `GET /api/v1/health/` via le port Angular | HTTP 200, `{"status":"ok","database":"ok"}`. |
| Arrêt réel de PostGIS | HTTP 503, `{"code":"DEPENDENCY_UNAVAILABLE","message":"Dépendance indisponible","details":{}}`. |
| `loaddata core_demo`, puis recréation de `db` avec le même volume | La lecture en base retrouve l’UUID `b54818b0-857a-4b48-b22a-d40f45f84219`. |
| `GET /api/v1/schema/` avec un Bearer d’équipe | HTTP 200, document 3.0.3 contenant les chemins `/api/v1/health/` et `/api/v1/schema/`. En accès anonyme, HTTP 401 avec `AUTHENTICATION_ERROR`. |
| Swagger avec un JWT d’équipe | HTTP 200 HTML. Le bundle JavaScript servi localement répond également 200. |
| Accueil Angular | Chrome a exécuté le client Angular via le port publié et affiché « API et base géographique disponibles. ». |

### Contrôles dans l’image finale

Les commandes suivantes ont été exécutées dans le conteneur backend avec Django 6.1.3 et GDAL 3.10.3. Le second passage de `migrate` utilisait le volume déjà peuplé.

| Commande | Résultat |
| --- | --- |
| `python manage.py check --fail-level WARNING` | Aucun problème, aucun avertissement masqué. |
| `python manage.py makemigrations --check --dry-run` | Aucun changement détecté. |
| `python manage.py migrate --noinput` | Aucune migration restante. Le compte de la fixture est toujours présent. |
| `pytest` | 26 réussites en 15,93 secondes sur une base de test distincte. |
| `ruff check .` | Tous les contrôles passent. |
| `python manage.py spectacular --file /tmp/schema.yaml --validate --fail-on-warn` | Succès. Le schéma exporté est disponible dans [backend/contracts/openapi.yaml](../../backend/contracts/openapi.yaml). |

Le workflow GitHub Actions est configuré. Sa première exécution distante aura lieu après publication de la branche. Proposition de commit local pour la revue vers `develop` — `feat(core): initialise le socle GeoDjango et le contrat API Mobi501`.
