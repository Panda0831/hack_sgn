# Recette du module Registry

## Accès à l’API

Les chemins sont relatifs à `/api/v1`. Les réponses sont des objets directs ou des listes paginées (`count`, `next`, `previous`, `results`, page_size 20, max 100). Les erreurs utilisent l’enveloppe Core `code`, `message`, `details`. Les documents sont envoyés en `multipart/form-data` et stockés hors de `MEDIA_ROOT`.

| Opération | Entrée | Succès | Erreurs principales |
| --- | --- | --- | --- |
| `GET /owners/` | query `page`, `page_size` | 200 paginé | 401, 403 |
| `POST /owners/` | aucun champ | 201 `id`, `user_id`, `status` (`PENDING`) | 401, 403, 409 si profil déjà créé |
| `GET /owners/{id}/` | aucun corps | 200 | 401, 403, 404 hors périmètre |
| `PATCH /owners/{id}/` | `{}` uniquement | 200 | 400 si champ inconnu, 403, 404 |
| `POST /owners/{id}/validate/` | `decision` `APPROVE`/`REJECT`, `reason` si refus | 200 | 400, 403, 404, 409 si déjà traité |
| `GET/POST /drivers/`, `GET/PATCH /drivers/{id}/`, `POST /drivers/{id}/validate/` | idem owners | idem | idem |
| `GET /vehicles/` | query `page`, `page_size` | 200 paginé | 401, 403 |
| `POST /vehicles/` | `registration_number`, `type`, `declared_zone` optionnelle | 201 `id`, `registration_number`, `type`, `owner_id`, `status`, `is_compliant` | 400, 401, 403, 409 doublon de plaque |
| `GET/PATCH /vehicles/{id}/` | champs métier modifiables seulement | 200 | 400, 401, 403, 404 |
| `POST /vehicles/{id}/validate/` | `decision`, `reason` | 200 | 400, 403, 404, 409 |
| `GET /documents/` | query `page`, `page_size` | 200 paginé | 401, 403 |
| `POST /documents/` | `vehicle_id` ou `driver_id`, `type`, `expires_on`, `file` | 201 `id`, `vehicle_id`, `driver_id`, `type`, `expires_on`, `status` | 400, 401, 403, 404, 409 |
| `GET/PATCH /documents/{id}/` | `expires_on`, `file` | 200 | 400, 401, 403, 404 |
| `POST /documents/{id}/validate/` | `decision`, `reason` | 200 | 400, 403, 404, 409 document expiré |
| `GET/POST /assignments/`, `GET/PATCH /assignments/{id}/` | `vehicle_id`, `driver_id`, `starts_at`, `ends_at` | 200/201 | 400, 401, 403, 404, 409 |

Aucune route `DELETE` ou `PUT` n’est exposée : les méthodes sont limitées explicitement et renvoient 405. Les statuts métier sont `PENDING`, `ACTIVE`, `REJECTED`, `SUSPENDED` ; la création produit `PENDING` et seule la validation municipale active ou rejette un dossier.

## Permissions

| Ressource | OWNER | DRIVER | MUNICIPAL_AGENT | DECISION_MAKER | POLICE | ADMIN |
| --- | --- | --- | --- | --- | --- | --- |
| owners | son profil | lecture des propriétaires liés | lecture + validation | lecture | refusé | lecture + validation |
| drivers | lecture des chauffeurs liés | son profil | lecture + validation | lecture | refusé | lecture + validation |
| vehicles | ses véhicules | véhicules assignés | lecture + validation + PATCH | lecture | refusé | idem agent |
| documents | documents de ses véhicules | ses documents | lecture + validation + dépôt | lecture | refusé | idem agent |
| assignments | affectations de ses véhicules | ses affectations (clôture) | lecture + écriture | lecture | refusé | idem agent |

Un objet hors périmètre renvoie 404 pour ne pas révéler son existence. La police n’accède pas directement au registre : elle passera par les services publics du module `control`.

## Migration et interfaces Python

La migration `registry.0001_initial` dépend de `accounts.0002_user_role` et de `AUTH_USER_MODEL`. Elle crée `Owner`, `Driver`, `Vehicle`, `Document`, `Assignment` et `ValidationAudit`, avec contraintes PostgreSQL (unicité insensible à la casse des plaques, cible exclusive véhicule/chauffeur, périodes d’affectation valides, index de lecture). La migration a été appliquée sur la base Core existante et sur une base de test neuve.

| Interface | Utilisation |
| --- | --- |
| `apps.registry.selectors.owners_for`, `drivers_for`, `vehicles_for`, `documents_for`, `assignments_for` | Lectures filtrées par rôle et propriété, avec `select_related`/`prefetch_related` |
| `apps.registry.services.get_vehicle_snapshot(vehicle)` | Instantané contrat + documents + `is_compliant` pour `control` |
| `apps.registry.services.get_driver_snapshot(driver)` | Instantané chauffeur + documents |
| `apps.registry.services.verify_assignment(vehicle, driver, at=None)` | `is_valid`, `assignment_id`, `reason_codes` (`NO_ASSIGNMENT`, `ASSIGNMENT_NOT_STARTED`, `ASSIGNMENT_EXPIRED`, `DRIVER_INACTIVE`, `VEHICLE_INACTIVE`) |
| `apps.registry.services.get_compliance_status(vehicle, at=None)` | `True`, `False` ou `None` si aucun document |
| `apps.registry.services.find_duplicate_records()` | Groupes déterministes : plaques proches, documents actifs multiples, affectations qui se chevauchent |
| `apps.registry.services.get_expiring_documents(days=30, at=None)` | Documents `ACTIVE` expirant dans la fenêtre |
| `apps.registry.events.*` | Signaux `owner_validated`, `driver_validated`, `vehicle_validated`, `document_validated`, `assignment_created`, émis via `transaction.on_commit` |

Règles déterministes retenues :

- Une plaque est comparée sur sa forme alphanumérique majuscule (`TM-501-0001` et `TM 501 0001` sont des doublons) ; la création renvoie 409.
- Un document est conforme s’il est `ACTIVE`, non expiré, et qu’un `OPERATING_PERMIT` actif existe pour le véhicule. `is_compliant` vaut `None` sans document, `False` sinon si une règle échoue.
- Un document expiré ne peut pas être approuvé (409).
- Toute modification de date ou de fichier d’un document non `PENDING` renvoie 409 : une correction exige un nouveau dépôt.
- Les affectations qui se chevauchent sont autorisées (deux chauffeurs sur un véhicule) mais signalées par `find_duplicate_records`.

## Fichiers privés

`PrivateFileStorage` écrit sous `PRIVATE_MEDIA_ROOT` (défaut `/app/private_media`), avec permissions `0600`, et refuse toute URL publique. Les noms de fichiers sont générés en UUID ; le type réel est vérifié par signature binaire (PDF, JPEG, PNG) et la taille est limitée à 5 Mo. Le volume Compose `private_media` assure la persistance.

## Démonstration reproductible

Depuis la racine du dépôt, avec le fichier `.env` de Core :

```bash
docker compose up -d --build --wait
docker compose exec backend python manage.py migrate
docker compose exec backend python manage.py loaddata accounts_demo registry_demo
```

Le jeu `registry_demo` contient un propriétaire, un chauffeur, un véhicule `TM-501-0001`, une autorisation d’exploitation et une affectation, tous reliés aux comptes fictifs de `accounts_demo`. Les fichiers des documents de fixture sont des métadonnées de démonstration ; les documents déposés par l’API sont réellement stockés.

Le parcours HTTP réel suivant a été exécuté sur la pile locale (port publié par Compose) : inscription d’un propriétaire, d’un second propriétaire et d’un chauffeur, création des profils, validation par un agent municipal, création et validation d’un véhicule, dépôt multipart et validation d’un document, création d’une affectation, lecture du véhicule conforme, contrôle 404 d’un tiers, 403 de la police, pagination, 409 de plaque dupliquée et 409 de revalidation. Les jetons ne sont jamais affichés.

```bash
export REGISTRY_BASE="http://$(docker compose port backend 8000)/api/v1"
# Inscrire et connecter les comptes, puis :
curl -s -X POST "$REGISTRY_BASE/owners/" \
  -H "Authorization: Bearer $OWNER_ACCESS" -H "Content-Type: application/json" -d '{}'
curl -s -X POST "$REGISTRY_BASE/owners/$OWNER_ID/validate/" \
  -H "Authorization: Bearer $AGENT_ACCESS" -H "Content-Type: application/json" \
  -d '{"decision":"APPROVE"}'
curl -s -X POST "$REGISTRY_BASE/vehicles/" \
  -H "Authorization: Bearer $OWNER_ACCESS" -H "Content-Type: application/json" \
  -d '{"registration_number":"TM-501-0001","type":"TUK_TUK","declared_zone":"Analakely"}'
curl -s -X POST "$REGISTRY_BASE/documents/" \
  -H "Authorization: Bearer $OWNER_ACCESS" \
  -F "vehicle_id=$VEHICLE_ID" -F "type=OPERATING_PERMIT" \
  -F "expires_on=2027-01-01" -F "file=@permit.pdf"
```

## Vérifications effectuées le 3 décembre 2026

| Commande dans le conteneur backend | Résultat observé |
| --- | --- |
| `python manage.py check --fail-level WARNING` | Aucun problème signalé. |
| `python manage.py makemigrations --check --dry-run` | Aucun changement détecté. |
| `python manage.py migrate --noinput` puis `migrate --check` | `registry.0001_initial` appliquée sur la base Core existante ; aucune migration restante. |
| `pytest -q` | 67 tests réussis, dont 17 nouveaux cas Registry. |
| `ruff check .` | Tous les contrôles passent. |
| `python manage.py spectacular --file /tmp/schema.yaml --validate --fail-on-warn` puis `cmp contracts/openapi.yaml /tmp/schema.yaml` | Schéma valide et identique à l’export du dépôt. |
| Parcours HTTP réel | 201/200/404/403/409 conformes au tableau ci-dessus ; fichier stocké sous `/app/private_media`, `media/` vide. |

La suite utilise une base PostGIS de test neuve. Elle couvre la création des profils, la validation et l’audit, les transitions interdites, les doublons de plaque, la cible exclusive des documents, les fichiers privés, les limites de taille et de format, la conformité, les documents expirés, les deux chauffeurs sur un véhicule, un chauffeur sur deux véhicules, les affectations expirées, les snapshots, les événements après commit, la pagination, les 401/403/404/405 et les rollbacks de création.

## Limites et points à confirmer

- Le contrat ne prévoit aucun endpoint de téléchargement de document ; les fichiers restent privés et ne sont pas exposés. Un accès contrôlé devra être ajouté avec l’intégrateur si `control` doit lire les pièces.
- Les types de documents ne sont pas énumérés par le contrat ; `OPERATING_PERMIT`, `INSURANCE`, `REGISTRATION_CARD`, `DRIVER_LICENSE` et `OTHER` sont proposés. La règle de conformité (permis d’exploitation actif) doit être confirmée par la mairie.
- `photo` et `declared_zone` ne figurent pas dans les réponses du contrat : la zone est acceptée en entrée seulement et la photo reste interne (admin/import).
- La création d’affectation est réservée au propriétaire du véhicule, aux agents et aux admins ; le chauffeur peut seulement clôturer ses propres affectations.
- `PATCH /owners/{id}/` et `PATCH /drivers/{id}/` n’ont aucun champ métier exposé : seul un corps vide renvoie 200, tout autre champ renvoie 400.
- Un doublon de plaque renvoie 409 sans liste de candidats dans `details` (l’enveloppe Core normalise le message) ; les candidats restent disponibles via `find_duplicate_records`.
- En cas de conflit d’unicité après écriture du fichier, un fichier orphelin peut subsister dans le stockage privé ; aucun nettoyage automatique n’est implémenté.
- Les tests de concurrence dédiés (créations simultanées de plaque/document) ne sont pas exécutés ; les contraintes PostgreSQL et `select_for_update` protègent les transitions.
- La CI GitHub n’a pas été lancée. La branche `feature/registry` est empilée sur `feature/accounts` car `develop` ne contient pas encore `accounts.0002_user_role`. Commit proposé : `feat(registry): ajoute le registre des propriétaires, véhicules, documents et affectations`.
