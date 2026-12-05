# Mobi’501

Mobi’501 est un prototype d’aide à la décision pour le recensement, la
validation et le contrôle des tuk-tuk et cyclo-pousse de Toamasina. Le dépôt
réunit une API Django REST, PostgreSQL/PostGIS, une application web Angular,
un prototype mobile Expo et cinq agents Gemini côté serveur.

## Architecture

| Composant | Rôle |
|---|---|
| `backend/apps/core` | Santé, schéma OpenAPI, erreurs, pagination et événements |
| `backend/apps/accounts` | Comptes UUID, rôles, JWT et administration |
| `backend/apps/registry` | Propriétaires, chauffeurs, véhicules, documents et affectations |
| `backend/apps/control` | QR Ed25519, inspections et synchronisation |
| `backend/apps/mobility` | Relèves et comptages PostGIS |
| `backend/apps/analytics` | Indicateurs, cartes, anomalies et simulations |
| `backend/apps/notifications` | Notifications internes et rappels Celery |
| `backend/apps/ai_agents` | Orchestration Gemini, outils autorisés et rapports asynchrones |
| `web/` | Application Angular et proxy API |
| `mobile/` | Prototype Expo du parcours d’agent de contrôle |

Le backend est un monolithe Django modulaire. Les modules partagent leurs
interfaces métier et leurs événements ; PostgreSQL/PostGIS reste la source de
vérité. Les services Compose sont `backend`, `frontend`, `db`, `redis`, `worker`
et `beat`.

## Démarrage local

Prérequis : Docker Compose v2 et Git. Depuis la racine du dépôt :

```bash
cp .env.example .env
```

Générer une clé Django et un mot de passe PostgreSQL distincts, puis les
renseigner dans `.env` :

```bash
openssl rand -hex 32
```

`GEMINI_KEY` est facultative au démarrage ; sans clé, les routes IA répondent
par une erreur de dépendance explicite plutôt que par une réponse simulée.
Pour activer Gemini, configurer `GEMINI_KEY` et `GEMINI_MODEL` dans `.env`.
Compose transmet ces deux variables à Django et au worker, sans les exposer
dans le dépôt.

```bash
docker compose up -d --build --wait
docker compose exec backend python manage.py migrate --noinput
```

Adresses par défaut :

- Web Angular : <http://localhost:4200/>
- API Django : <http://localhost:8000/api/v1/>
- Santé du backend : <http://localhost:8000/api/v1/health/>
- Swagger UI : <http://localhost:8000/api/docs/>
- Administration Django : <http://localhost:8000/admin/>

`BACKEND_PORT`, `BACKEND_BIND_ADDRESS` et `FRONTEND_PORT` sont configurables.
Pour un appareil mobile sur le réseau local, définir `BACKEND_BIND_ADDRESS=0.0.0.0`,
ajouter l’hôte à `DJANGO_ALLOWED_HOSTS`, puis indiquer l’adresse LAN dans
`mobile/.env`.

Les volumes Compose conservent PostgreSQL, Redis, les fichiers privés et
l’état de Celery Beat. Pour arrêter les services sans supprimer les données :

```bash
docker compose down
```

N’utiliser `docker compose down -v` que si la suppression des volumes et des
données locales est voulue.

## Comptes et données de démonstration

Créer un compte d’administration avec :

```bash
docker compose exec backend python manage.py createsuperuser
```

Attribuer les rôles métier aux comptes depuis Django Admin. Les rôles
privilégiés ne sont pas ouverts à l’inscription publique. Il n’existe pas de
mot de passe partagé ou de compte agent préconfiguré.

Les fixtures reproductibles sont chargées explicitement après migration :

```bash
docker compose exec backend python manage.py loaddata core_demo
docker compose exec backend python manage.py loaddata accounts_demo registry_demo
```

Elles contiennent des identités fictives avec des mots de passe inutilisables.
Créer des identifiants locaux de démonstration séparément ; ne pas réutiliser
de secret réel.

Pour peupler les écrans Mobi’501 avec un jeu étendu de scénarios fictifs
(statuts de dossiers, échéances, QR révoqué, contrôles, signalements,
notifications, titres officiels, comptages et états IA), lancer en mode DEBUG :

```bash
docker compose exec backend python manage.py seed_mobi501
```

Cette commande est répétable et ne supprime pas les données existantes. Elle
crée des comptes et des enregistrements réservés au développement ; ne pas
l’exécuter sur un environnement de production.

La génération de clé QR de développement est disponible avec
`python manage.py generate_control_qr_key --kid dev`. Conserver les clés
anciennes dans `CONTROL_QR_KEYS` lors d’une rotation et choisir la nouvelle
avec `CONTROL_QR_ACTIVE_KID`. Les clés privées restent côté serveur.

## API

Toutes les routes métier sont sous `/api/v1/`. L’authentification utilise JWT
Bearer ; les réponses sont JSON, les listes sont paginées et les erreurs suivent
l’enveloppe Core `code`, `message`, `details`.

| Domaine | Principales routes |
|---|---|
| Comptes | `/auth/register/`, `/auth/login/`, `/auth/refresh/`, `/auth/me/` |
| Registry | `/owners/`, `/drivers/`, `/vehicles/`, `/documents/`, `/assignments/` |
| Control | `/qr/verify/`, `/inspections/`, `/sync/pull/`, `/sync/push/`, routes QR |
| Mobility | `/shifts/`, `/traffic-counts/` |
| Analytics | `/analytics/overview/`, `/heatmap/`, `/anomalies/`, `/traffic/`, `/simulation/` |
| Notifications | `/notifications/`, `/unread-count/`, `/read/`, `/read-all/` |
| AI Agents | `/ai/chat/`, `/verify/`, `/fraud/`, `/mobility/`, `/advice/`, `/report/`, `/history/` |

Le schéma est servi à `/api/v1/schema/` et documenté dans
[`backend/contracts/openapi.yaml`](backend/contracts/openapi.yaml). Les
permissions par rôle et par objet, les statuts et les exemples sont décrits
dans [`09_CONTRATS_API.md`](09_CONTRATS_API.md). La santé publique répond avec
`{"status":"ok","database":"ok"}` lorsque la base PostGIS est disponible.

## Vérifications

Les commandes principales s’exécutent dans l’image backend :

```bash
docker compose exec backend python manage.py check
docker compose exec backend python manage.py makemigrations --check --dry-run
docker compose exec backend python manage.py migrate --noinput
docker compose exec backend pytest
docker compose exec backend ruff check .
docker compose exec backend python manage.py spectacular \
  --file /tmp/schema.yaml --validate --fail-on-warn
```

Tests web Angular :

```bash
cd web
npm ci
npm test -- --watch=false
npm run build
```

Les résultats de validation par domaine et les limites observées sont consignés
dans [`docs/validation/`](docs/validation/). La configuration CI est dans
[`.github/workflows/ci.yml`](.github/workflows/ci.yml).

## État et limites connues

- Les tests backend mockent Gemini ; aucun appel externe ni coût fournisseur
  n’est nécessaire pour la CI. Le test d’un vrai modèle requiert une clé et doit
  être lancé explicitement.
- Les événements métier passent par `transaction.on_commit`, sans outbox
  durable : une indisponibilité du broker au moment de publier peut perdre un
  événement.
- L'application mobile vérifie les QR signés hors ligne, conserve le snapshot
  et les contrôles/signalements en attente dans SQLite, puis reprend leur envoi
  avec les preuves privées. Le cache hors ligne expose un booléen de conformité
  plutôt que les dates détaillées des pièces; la note d'un contrôle n'est pas
  encore transmise par `sync/push/`.
- Les comptages ne sont pas encore modifiables ni mis en file hors ligne. Les
  notifications sont internes à l'application; SMS et push serveur ne sont pas
  activés.
- Les zones de comptage sont des libellés déclarés, pas des polygones de
  quartier. Les agrégats décrivent les observations disponibles et ne prouvent
  ni densité totale du trafic, ni saturation, ni fraude.
- Les notifications SMS/Push ne sont pas activées. Les décisions de conformité
  et de quota restent humaines.

Le contexte fonctionnel complet se trouve dans
[`Mobi501_Cahier_des_charges_v1.1_Gemini.md`](Mobi501_Cahier_des_charges_v1.1_Gemini.md)
et le plan d’architecture dans
[`BACKEND_DEVELOPMENT_PLAN.md`](BACKEND_DEVELOPMENT_PLAN.md).
