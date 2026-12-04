# Recette du module Accounts

## Accès à l’API

Les chemins sont relatifs à `/api/v1`. Les requêtes POST acceptent un objet JSON. Un appel qui échoue retourne l’enveloppe Core `code`, `message`, `details`.

| Opération | Entrée | Succès | Erreurs principales |
| --- | --- | --- | --- |
| `POST /auth/register/` | JSON | 403 ; inscription publique désactivée | 403 |
| `POST /auth/login/` | `email`, `password` | 200 avec `access` et `refresh` | 400 pour un corps incomplet, 401 pour des identifiants incorrects ou un compte inactif, 429 avec `Retry-After` lorsque la limite est atteinte, 503 si Redis est indisponible |
| `POST /auth/refresh/` | `refresh` | 200 avec une nouvelle paire `access`, `refresh` | 400 si le champ manque, 401 pour un jeton invalide, expiré, déjà consommé ou un compte inactif ou supprimé |
| `GET /auth/me/` | En-tête `Authorization: Bearer <access>` | 200 avec `id`, `email`, `role` du titulaire | 401 sans jeton d’accès valide |
| `POST /auth/password-reset/request/` | `email` | 200 avec message générique; envoi si le compte est actif | 400 pour e-mail invalide |
| `POST /auth/password-reset/confirm/` | `uid`, `token`, `new_password` | 200 après validation du jeton et du mot de passe | 400 si le jeton est invalide/expiré ou le mot de passe faible |

Le serveur conserve un seul rôle métier par compte conformément au contrat. Un superutilisateur Django peut provisionner les six rôles dans `/admin/accounts/user/`. Les comptes titulaires sont provisionnés par la municipalité; le signup public reste désactivé. L’attribution d’un rôle métier ne confère pas de droits de gestion Django. Les comptes créés par API reçoivent un identifiant de connexion interne généré. Les comptes du site Django conservent leur nom d’utilisateur existant.

La limitation de connexion utilise un compteur Redis atomique, partagé entre les processus Django, avec dix requêtes par fenêtre fixe d’une minute et par adresse réseau directe. Les clients passant par le même proxy partagent ce quota. Les clés Redis contiennent une empreinte de l’adresse. La rotation des refresh est sérialisée sur le compte dans PostgreSQL et SimpleJWT inscrit l’ancien jeton sur liste noire. Le client doit conserver la dernière paire reçue.

## Migration et interfaces Python

La migration `accounts.0002_user_role` succède à la migration UUID fournie par Core. Elle ajoute le champ `role` avec une contrainte PostgreSQL sur les six valeurs. Les superutilisateurs existants reçoivent `ADMIN` et les autres comptes existants reçoivent `OWNER`. Un administrateur peut ensuite affecter leur rôle métier aux agents déjà présents. La fixture Core a conservé son UUID et ses données après la mise à niveau.

| Interface | Utilisation |
| --- | --- |
| `apps.accounts.models.UserRole` | Six constantes de rôle partagées par les modules Django |
| `apps.accounts.selectors.get_user_role(user)` | Renvoie le rôle de l’utilisateur actif ou `None` pour un utilisateur anonyme ou inactif |
| `apps.accounts.permissions.HasRole` | Déclarer `allowed_roles = (UserRole.POLICE, ...)` sur la vue. Une liste vide refuse l’accès. |
| `apps.accounts.permissions.IsCurrentUser` | Vérifie que l’objet `User` retourné est l’utilisateur authentifié. Les autres domaines doivent filtrer leurs objets selon leur propre relation de propriété. |
| `apps.accounts.services.register_user(*, email, password, role)` | Valide le rôle public et le mot de passe, le hache et enregistre le compte de façon atomique. Les erreurs de champ sont des `ValidationError` Django. |

Les routes, serializers, services, permissions, migrations, fixtures et tests se trouvent dans `backend/apps/accounts/`. Le [schéma OpenAPI](../../backend/contracts/openapi.yaml) décrit l’authentification, l’administration et les opérations de récupération du mot de passe. Les endpoints publics `POST /api/v1/auth/password-reset/request/` et `POST /api/v1/auth/password-reset/confirm/` utilisent une réponse générique pour la demande, puis un `uid` et un jeton Django à usage unique pour confirmer le nouveau mot de passe.

## Démonstration reproductible

Depuis la racine du dépôt et avec le fichier `.env` de Core, lancer les services et appliquer la migration.

```bash
docker compose up -d --build --wait
docker compose exec backend python manage.py migrate
docker compose exec backend python manage.py loaddata accounts_demo
```

La fixture contient deux comptes fictifs aux UUID fixes, l’un propriétaire et l’autre chauffeur. Leurs mots de passe sont inutilisables. Le script suivant crée un nouveau chauffeur de démonstration avec un e-mail unique et un mot de passe aléatoire, puis exerce les quatre routes sans afficher de jetons. Il utilise le port réellement publié par Compose.

```bash
export ACCOUNTS_BASE="http://$(docker compose port backend 8000)/api/v1/auth"
python3 - <<'PY'
import json, os, secrets
from urllib.request import Request, urlopen

base = os.environ["ACCOUNTS_BASE"]
credentials = {"email": f"demo-{secrets.token_hex(6)}@example.test", "password": secrets.token_urlsafe(28)}

def call(path, data=None, access=None):
    headers = {"Content-Type": "application/json"}
    if access:
        headers["Authorization"] = f"Bearer {access}"
    body = json.dumps(data).encode() if data is not None else None
    with urlopen(Request(f"{base}/{path}/", body, headers), timeout=8) as response:
        print(path, response.status)
        return json.load(response)

profile = call("register", dict(credentials, role="DRIVER"))
pair = call("login", credentials)
assert call("me", access=pair["access"]) == profile
pair = call("refresh", {"refresh": pair["refresh"]})
assert call("me", access=pair["access"]) == profile
print(profile)
PY
```

Pour consulter le schéma interactif, utiliser une session d’équipe sur `/api/docs/`. Pour vérifier l’isolation, les permissions et la concurrence sur une base de test séparée, lancer `docker compose exec backend pytest apps/accounts`.

## Vérifications effectuées le 3 décembre 2026

Sur la pile de recette locale, un parcours HTTP réel avec un compte temporaire a produit successivement 201 à l’inscription, 400 pour le doublon, 401 sur le profil anonyme, 200 à la connexion, 200 sur le profil authentifié, 200 au renouvellement, 401 au rejeu de l’ancien refresh, puis 200 sur le profil avec le nouvel access. Le compte et ses jetons de recette ont été supprimés.

| Commande dans le conteneur backend | Résultat observé |
| --- | --- |
| `python manage.py check --fail-level WARNING` | Aucun problème signalé. |
| `python manage.py makemigrations --check --dry-run` | Aucun changement détecté. |
| `python manage.py migrate --noinput` | `accounts.0002_user_role` appliquée sur la base Core existante. Le deuxième passage ne trouve aucune migration restante. |
| `pytest -q` | 50 tests réussis en 34,16 secondes, dont 24 nouveaux cas Accounts. Le run final ne signale aucun avertissement. |
| `ruff check .` | Tous les contrôles passent. |
| `python manage.py spectacular --file /tmp/schema.yaml --validate --fail-on-warn` puis `cmp contracts/openapi.yaml /tmp/schema.yaml` | Schéma valide et identique à l’export du dépôt. |

La suite a utilisé une base PostGIS de test neuve. Elle couvre la mise à niveau d’anciens comptes, l’isolation par jeton, les rôles, les droits d’administration, les mots de passe, les expirations et la limite Redis. Les inscriptions concurrentes avec le même e-mail ont donné 201 et 400. Les renouvellements concurrents du même jeton ont donné 200 et 401.

La branche locale `feature/accounts` part du commit Core publié `acda372`. Au démarrage du travail, `develop` local précédait Core et le distant ne possédait aucune branche `develop`. L’intégration proposée est une PR Accounts vers `develop` une fois Core intégré. La CI GitHub pour Accounts reste à exécuter lors de la publication. Commit proposé — `feat(accounts): ajoute les rôles et l’authentification JWT par e-mail`.
