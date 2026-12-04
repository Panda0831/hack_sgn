# Recette du module Registry

## Accès à l’API

Les chemins sont relatifs à `/api/v1`. Les réponses sont des objets directs ou des listes paginées (`count`, `next`, `previous`, `results`, page_size 20, max 100). Les erreurs utilisent l’enveloppe Core `code`, `message`, `details`. Les documents sont envoyés en `multipart/form-data` et stockés hors de `MEDIA_ROOT`.

| Opération                                                                        | Entrée                                                                                 | Succès                                                                        | Erreurs principales                                 |
| -------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------- | --------------------------------------------------- | ------- | ----------------------- |
| `GET /owners/`                                                                   | query `page`, `page_size`                                                              | 200 paginé                                                                    | 401, 403                                            |
| `POST /owners/`                                                                  | titulaire : corps vide; municipalité : champs du profil et photo                       | 201 profil `PENDING` lié au titulaire ou créé par la municipalité             | 400, 401, 403, 409 si profil déjà créé              |
| `GET /owners/{id}/`                                                              | aucun corps                                                                            | 200                                                                           | 401, 403, 404 hors périmètre                        |
| `PATCH /owners/{id}/`                                                            | titulaire du profil ou admin : `first_name`, `last_name`, `phone`, CIN, adresse, photo | 200                                                                           | 400 si champ inconnu, 403, 404                      |
| `POST /owners/{id}/validate/`                                                    | `decision` `APPROVE`/`REJECT`, `reason` si refus                                       | 200                                                                           | 400, 403, 404, 409 si déjà traité                   |
| `GET/POST /drivers/`, `GET/PATCH /drivers/{id}/`, `POST /drivers/{id}/validate/` | idem owners                                                                            | idem                                                                          | idem                                                |
| `GET /vehicles/`                                                                 | query `page`, `page_size`                                                              | 200 paginé                                                                    | 401, 403                                            |
| `POST /vehicles/`                                                                | `registration_number`, `type`, `declared_zone` optionnelle                             | 201 `id`, `registration_number`, `type`, `owner_id`, `status`, `is_compliant` | 400, 401, 403, 409 doublon de plaque                |
| `GET/PATCH /vehicles/{id}/`                                                      | champs métier modifiables seulement                                                    | 200                                                                           | 400, 401, 403, 404                                  |
| `POST /vehicles/{id}/validate/`                                                  | `decision`, `reason`                                                                   | 200                                                                           | 400, 403, 404, 409                                  |
| `GET /documents/`                                                                | query `page`, `page_size`                                                              | 200 paginé                                                                    | 401, 403                                            |
| `POST /documents/`                                                               | exactement un `owner_id`, `vehicle_id` ou `driver_id`, `type`, `expires_on`, `file`    | 201 `id`, cible, `type`, `expires_on`, `status`                               | 400, 401, 403, 404, 409                             |
| `GET/PATCH /documents/{id}/`                                                     | `expires_on`, `file`                                                                   | 200                                                                           | 400, 401, 403, 404                                  |
| `POST /documents/{id}/validate/`                                                 | `decision`, `reason`                                                                   | 200                                                                           | 400, 403, 404, 409 document expiré                  |
| `GET/POST /assignments/`, `GET/PATCH /assignments/{id}/`                         | `vehicle_id`, `driver_id`, `starts_at`, `ends_at`; liste: `status=active               | ended                                                                         | all`                                                | 200/201 | 400, 401, 403, 404, 409 |
| `POST /issued-documents/issue/`                                                  | `document_type` et `driver_id` ou `vehicle_id`, en-tête `Idempotency-Key`              | 202 en création, 200 au rejeu                                                 | 400, 403, 409, 503 si aucun template approuvé       |
| `GET /issued-documents/` et `GET /issued-documents/{id}/`                        | filtres `document_type`, `status`, `driver_id`, `vehicle_id`                           | 200, titres limités au rôle et au titulaire                                   | 400, 403, 404                                       |
| `GET /issued-documents/{id}/download/`                                           | aucun corps                                                                            | 200 PDF privé, `no-store`                                                     | 403, 404, 409 en attente, 503 stockage indisponible |
| `GET /issued-documents/verify/{token}/`                                          | jeton du QR                                                                            | 200 statut courant, validité et échéance, sans identité                       | 403, 404, 429                                       |
| `POST /issued-documents/{id}/revoke/`                                            | `reason`                                                                               | 200                                                                           | 400, 403, 404                                       |
| `POST /issued-documents/{id}/renew/`                                             | en-tête `Idempotency-Key`, corps vide                                                  | 202 en création, 200 au rejeu                                                 | 400, 403, 404, 409                                  |

## Titres officiels F14

Les templates versionnés se gèrent dans l’administration Django (`CertificateTemplate`). Un agent habilité enregistre la version, sa durée de validité et son approbateur ; un seul template approuvé et actif est autorisé par type de titre. Sans template approuvé, la délivrance renvoie 503. Le PDF utilise les templates HTML versionnés du backend : une version non approuvée ne peut pas être générée. Le mode démo reste marqué « SPÉCIMEN — NON OFFICIEL » et ne produit jamais un titre valide.

La délivrance exige une décision explicite d’un agent municipal ou d’un admin et une clé `Idempotency-Key`. Les certificats de capacité reçoivent `CC-AAAA-NNNNNN`, les autorisations d’exploitation `AE-AAAA-NNNNNN`; le compteur est verrouillé par type et année dans PostgreSQL. Le PDF est créé par Celery, écrit dans `PRIVATE_MEDIA_ROOT`, empreinté en SHA-256 et vérifiable par QR signé. Le QR expose uniquement le jeton opaque et le endpoint de vérification.

Le téléchargement est limité au bénéficiaire, aux agents municipaux et aux admins. La vérification est réservée aux rôles police et municipal, admins inclus. La révocation et le renouvellement sont réservés aux agents municipaux et aux admins. Un renouvellement atomique révoque l’ancien titre, crée le nouveau, lie les deux en base et rejoue la même réponse pour la même clé d’idempotence. Les événements d’émission et d’échec alimentent les notifications; le rappel quotidien couvre J-30, J-7, J-1 et J.

Dans l’interface Angular `/registre`, l’onglet « Titres officiels » gère la liste,
l’émission (chauffeur pour le certificat, véhicule pour l’autorisation), le PDF
privé, la révocation et le renouvellement. Le rôle `ADMIN` est autorisé à ces
opérations au niveau API, sélecteur et service métier. La console ne présente
jamais les jetons QR en clair.

Migrations ajoutées : `registry.0005_issueddocumentsequence_certificatetemplate` et `registry.0006_issueddocument_renewed_from`. Contrat OpenAPI : `backend/contracts/openapi.yaml`.

Aucune route `DELETE` ou `PUT` n’est exposée : les méthodes sont limitées explicitement et renvoient 405. Les statuts métier sont `PENDING`, `ACTIVE`, `REJECTED`, `SUSPENDED` ; la création produit `PENDING` et seule la validation municipale active ou rejette un dossier.

## Permissions

| Ressource   | OWNER                         | DRIVER                         | MUNICIPAL_AGENT              | DECISION_MAKER | POLICE | ADMIN                |
| ----------- | ----------------------------- | ------------------------------ | ---------------------------- | -------------- | ------ | -------------------- |
| owners      | son profil                    | lecture des propriétaires liés | lecture + validation         | lecture        | refusé | lecture + validation |
| drivers     | lecture des chauffeurs liés   | son profil                     | lecture + validation         | lecture        | refusé | lecture + validation |
| vehicles    | ses véhicules                 | véhicules assignés             | lecture + validation + PATCH | lecture        | refusé | idem agent           |
| documents   | documents de ses véhicules    | ses documents                  | lecture + validation + dépôt | lecture        | refusé | idem agent           |
| assignments | affectations de ses véhicules | ses affectations (clôture)     | lecture + écriture           | lecture        | refusé | idem agent           |

Un objet hors périmètre renvoie 404 pour ne pas révéler son existence. Les titulaires peuvent créer et modifier uniquement leurs propres dossiers; les décisions de validation restent réservées à la municipalité. La police n’accède pas directement au registre : elle passera par les services publics du module `control`.

## Migration et interfaces Python

Les migrations `registry.0001_initial` et `registry.0002_secure_registry_updates` dépendent de `accounts.0002_user_role` et de `AUTH_USER_MODEL`. La première crée `Owner`, `Driver`, `Vehicle`, `Document`, `Assignment` et `ValidationAudit`, avec contraintes PostgreSQL (unicité insensible à la casse des plaques, cible exclusive véhicule/chauffeur, périodes d’affectation valides, index de lecture). La seconde ajoute les champs de profil (`first_name`, `last_name`, `phone`) et la contrainte d’unicité sur la plaque normalisée (majuscules, caractères non alphanumériques retirés). Les migrations ont été appliquées sur la base Core existante et sur une base de test neuve.

| Interface                                                                                               | Utilisation                                                                                                                                                                                                           |
| ------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `apps.registry.selectors.owners_for`, `drivers_for`, `vehicles_for`, `documents_for`, `assignments_for` | Lectures filtrées par rôle et propriété, avec `select_related`/`prefetch_related`                                                                                                                                     |
| `apps.registry.services.get_vehicle_snapshot(vehicle)`                                                  | Instantané contrat + documents + `is_compliant` pour `control`                                                                                                                                                        |
| `apps.registry.services.get_driver_snapshot(driver)`                                                    | Instantané chauffeur + documents                                                                                                                                                                                      |
| `apps.registry.services.verify_assignment(vehicle, driver, at=None)`                                    | `is_valid`, `assignment_id`, `reason_codes` (`NO_ASSIGNMENT`, `ASSIGNMENT_NOT_STARTED`, `ASSIGNMENT_EXPIRED`, `DRIVER_INACTIVE`, `VEHICLE_INACTIVE`)                                                                  |
| `apps.registry.services.verify_assignment(vehicle_id=..., driver_id=...)`                               | Interface canonique pour `control` : `status` (`VALID`, `INVALID`, `UNKNOWN`) et `reason_code`                                                                                                                        |
| `apps.registry.services.get_compliance_status(vehicle, at=None)`                                        | `True`, `False` ou `None` si aucun document                                                                                                                                                                           |
| `apps.registry.services.find_duplicate_records()`                                                       | Groupes déterministes : plaques proches, documents actifs multiples, affectations qui se chevauchent                                                                                                                  |
| `apps.registry.services.get_expiring_documents(days=30, at=None)`                                       | Documents `ACTIVE` expirant dans la fenêtre                                                                                                                                                                           |
| `apps.registry.events.*`                                                                                | Événements publiés via `apps.core.events.publish_event` après commit ; adaptateur vers les signaux historiques `owner_validated`, `driver_validated`, `vehicle_validated`, `document_validated`, `assignment_created` |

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

| Commande dans le conteneur backend                                                                                                  | Résultat observé                                                                                                                      |
| ----------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------- |
| `python manage.py check --fail-level WARNING`                                                                                       | Aucun problème signalé.                                                                                                               |
| `python manage.py makemigrations --check --dry-run`                                                                                 | Aucun changement détecté.                                                                                                             |
| `python manage.py migrate --noinput` puis `migrate --check`                                                                         | `registry.0001_initial` et `registry.0002_secure_registry_updates` appliquées sur la base Core existante ; aucune migration restante. |
| `pytest -q`                                                                                                                         | 91 tests réussis, dont 41 cas Registry (concurrence, administration, permissions et régressions incluses).                            |
| `ruff check .`                                                                                                                      | Tous les contrôles passent.                                                                                                           |
| `python manage.py spectacular --file /tmp/schema.yaml --validate --fail-on-warn` puis `cmp contracts/openapi.yaml /tmp/schema.yaml` | Schéma valide et identique à l’export du dépôt.                                                                                       |
| Parcours HTTP réel                                                                                                                  | 201/200/404/403/409 conformes au tableau ci-dessus ; fichier stocké sous `/app/private_media`, `media/` vide.                         |

La suite utilise une base PostGIS de test neuve. Elle couvre la création des profils, la validation et l’audit, les transitions interdites, les doublons de plaque, la cible exclusive des documents, les fichiers privés, les limites de taille et de format, la conformité, les documents expirés, les deux chauffeurs sur un véhicule, un chauffeur sur deux véhicules, les affectations expirées, les snapshots, les événements après commit, la pagination, les 401/403/404/405, les rollbacks de création, la concurrence sur les plaques, les décisions d’administration, la clôture d’affectation par le chauffeur et les régressions de verrouillage.

## Limites et points à confirmer

- Le contrat ne prévoit aucun endpoint de téléchargement de document ; les fichiers restent privés et ne sont pas exposés. Un accès contrôlé devra être ajouté avec l’intégrateur si `control` doit lire les pièces.
- Les types de documents ne sont pas énumérés par le contrat ; `OPERATING_PERMIT`, `INSURANCE`, `REGISTRATION_CARD`, `DRIVER_LICENSE` et `OTHER` sont proposés. La règle de conformité (permis d’exploitation actif) doit être confirmée par la mairie.
- La zone est acceptée en entrée. La photo est déposée par un agent habilité via le formulaire d’administration du véhicule et reste dans le stockage privé.
- La création d’affectation est réservée au propriétaire du véhicule, aux agents et aux admins ; le chauffeur peut seulement clôturer ses propres affectations.
- Les PATCH propriétaire/chauffeur acceptent désormais le prénom, le nom et le téléphone, conformément à la demande utilisateur. Les trois champs sont aussi présents dans les réponses, avec une chaîne vide par défaut pour les anciens dossiers.
- Un doublon de plaque renvoie 409 sans liste de candidats dans `details` (l’enveloppe Core normalise le message) ; les candidats restent disponibles via `find_duplicate_records`.
- Les fichiers nouvellement écrits sont supprimés si l’enregistrement échoue dans le service. Une transaction externe annulée ultérieurement ou une interruption du processus peut laisser un orphelin. La commande `cleanup_registry_uploads` compte les fichiers non référencés âgés de plus de 24 heures. Son option `--delete` effectue le nettoyage. Elle préserve les fichiers référencés et les dépôts récents.
- Un test de concurrence dédié vérifie les créations de plaques équivalentes. Les tests de régression vérifient aussi les modifications à partir d’une instance chargée avant une décision administrative.
- La CI GitHub n’a pas été lancée. La branche `feature/registry` est empilée sur `feature/accounts` car `develop` ne contient pas encore `accounts.0002_user_role`. Commit initial : `c0dff92` ; le durcissement issu de la revue est inclus dans le commit de correction.

## Historique de la revue du commit c0dff92

Les observations ci-dessous décrivent la version avant correction. La section suivante détaille les correctifs et leur recette.

La comparaison porte sur le prompt 03, les conventions communes appliquées à Accounts, le contrat REST et les interfaces décrites dans le plan backend. Les empreintes des fichiers Registry du conteneur testé correspondent à celles du dépôt.

### Contrôles relancés

Les commandes suivantes ont réussi dans le conteneur backend.

- `python manage.py check --fail-level WARNING`
- `python manage.py makemigrations --check --dry-run`
- `python manage.py migrate --check`
- `pytest -q` avec 67 réussites en 77,50 secondes
- `ruff check .`
- `python manage.py spectacular --file /tmp/registry-review-schema.yaml --validate --fail-on-warn`
- Comparaison de cet export avec `contracts/openapi.yaml`

La migration était déjà appliquée à la base locale. La suite recrée une base PostGIS de test. La CI distante reste à vérifier.

### Défauts reproduits par des tests supplémentaires

Sept tests temporaires, exécutés sur la base PostGIS de test, échouent sur le comportement attendu. Ils sont conservés dans `/tmp/test_registry_review.py` du conteneur backend. La commande de reproduction est `docker compose exec backend pytest -q -s --tb=short -c /app/pyproject.toml /tmp/test_registry_review.py`. Ce fichier temporaire disparaîtra à la recréation du conteneur.

| Priorité | Défaut observé                                                                                                                                                                                  | Conséquence et correction nécessaire                                                                                                                                                                   |
| -------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Haute    | Une instance de document chargée avant son approbation peut être enregistrée par `update_document` après l’approbation. Le statut redevient `PENDING` avec un audit `APPROVE` toujours présent. | Verrouiller et relire le document dans la transaction de modification avant de vérifier son statut. Vérifier également les autres mises à jour qui enregistrent une instance potentiellement ancienne. |
| Haute    | L’administration Django permet de passer un document expiré à `ACTIVE`, avec zéro `ValidationAudit`.                                                                                            | Faire passer les décisions administratives par le service de validation et empêcher l’édition directe des champs de décision.                                                                          |
| Haute    | Un chauffeur envoie `PATCH /assignments/{id}/` avec `{"ends_at": null}` sur une affectation terminée et reçoit 200.                                                                             | Encadrer la clôture autorisée au chauffeur pour empêcher la réouverture ou la prolongation de son affectation.                                                                                         |
| Haute    | Deux créations concurrentes de plaques `TM-8888` et `TM8888` réussissent. Le contrôle Python considère pourtant ces plaques comme identiques.                                                   | Aligner la contrainte PostgreSQL sur la même normalisation que le contrôle métier.                                                                                                                     |
| Moyenne  | Une affectation créée après commit produit zéro événement dans `apps.core.events.domain_event`.                                                                                                 | Utiliser le mécanisme partagé `publish_event` avec les types et métadonnées attendus. Les signaux Registry actuels forment un second mécanisme de diffusion.                                           |
| Moyenne  | Un appel direct à `validate_registry_object` avec un acteur propriétaire active le véhicule.                                                                                                    | Vérifier le rôle municipal/admin dans le service public, en complément de la permission HTTP déjà présente.                                                                                            |
| Moyenne  | Un GET authentifié sur `/vehicles/{id}/validate/` lève `AttributeError` parce que la vue ne possède pas `read_roles`.                                                                           | Gérer les méthodes non prises en charge avant cet accès ou définir une politique complète, afin d’obtenir une réponse contrôlée. Le serveur renvoie actuellement 500.                                  |

### Écarts supplémentaires relevés par lecture

- Le plan décrit `verify_assignment(*, vehicle_id, driver_id)` avec une réponse `status` et `reason_code`. Registry expose `verify_assignment(vehicle, driver, at=None)` avec `is_valid`, `assignment_id` et `reason_codes`. Cette interface doit être harmonisée avec Control avant intégration.
- La photo véhicule requise par le prompt existe en base, mais les serializers ne l’acceptent pas et l’administration exclut ce champ. Le parcours de dépôt de photo reste à définir dans le contrat puis à implémenter.
- Les profils propriétaire/chauffeur proposent un PATCH vide. Les champs métier modifiables restent à préciser pour satisfaire le parcours de modification.
- Le risque de fichiers orphelins après conflit ou rollback est déjà identifié dans le rapport initial et reste présent.

Registry reprend les conventions UUID, JWT, pagination, erreurs normalisées, services et selectors, et utilise `get_user_role` d’Accounts. Les défauts reproduits empêchent toutefois de considérer sa conformité fonctionnelle comme complète. La présente revue ajoute ce constat au rapport de validation.

## Corrections de la revue

- Les modifications de véhicule, document et affectation relisent leur ligne sous verrou PostgreSQL dans une transaction. Un document approuvé entre la lecture et la modification est refusé.
- La validation contrôle le rôle municipal/admin dans le service. Dans l’administration, un formulaire de décision propose approbation ou refus avec motif. Les champs de décision et les relations sont en lecture seule. Les créations et les autres écritures métier passent par l’API.
- Un chauffeur peut raccourcir son affectation avec une date passée, supérieure au début. La suppression de la fin, sa prolongation ou une clôture future sont refusées.
- La migration `registry.0002_secure_registry_updates` ajoute les champs de profil et une contrainte sur les plaques converties en majuscules et privées des caractères autres que A–Z et 0–9. Si une base existante contient des doublons équivalents, la migration s’arrête avec une indication de diagnostic et conserve les données.
- Registry publie désormais dans `apps.core.events.publish_event`. Les abonnés historiques reçoivent leurs signaux via un adaptateur branché au mécanisme Core. Les événements de décision incluent la référence métier, le destinataire, l’UUID d’événement et l’horodatage. Les exceptions des abonnés sont isolées par la diffusion robuste.
- Les GET, HEAD et OPTIONS authentifiés sur les routes de validation renvoient 405.
- `verify_assignment(vehicle_id=..., driver_id=...)` fournit `status` et `reason_code`, avec `UNKNOWN` si un dossier manque. Les anciens appels positionnels conservent leur forme de réponse.
- Le dépôt privé de photo est accessible dans l’administration du véhicule, avec limite de taille et contrôle de signature JPEG/PNG.
- Les champs `first_name`, `last_name` et `phone` sont modifiables par le titulaire de son profil. Leur ajout aux réponses et aux exemples est répercuté dans le contrat et OpenAPI.

Le test de migration Accounts restaure désormais toutes les migrations terminales, y compris Registry, avant de rendre la main aux tests suivants.

### État final après corrections

Les contrôles finaux ont été relancés dans le conteneur backend reconstruit : `check`, `makemigrations --check`, `migrate --check`, `pytest -q` (**91 réussites**, dont **41 Registry**), `ruff check .`, `spectacular --validate --fail-on-warn` et comparaison `cmp` du schéma avec `contracts/openapi.yaml` (identique). Le test de clôture d’affectation n’utilise plus d’heure fixe : il calcule ses dates à partir de `timezone.now()`.
