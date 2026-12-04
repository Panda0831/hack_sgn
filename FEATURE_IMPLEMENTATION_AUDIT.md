# Audit d’implémentation des fonctionnalités — Mobi’501

**Date de l’audit :** 4 décembre 2026  
**Périmètre :** code source backend, tests existants, configuration Celery, Angular et React Native. Cet audit n’implémente aucune fonctionnalité et ne modifie aucun code métier.

## Synthèse

Le projet possède déjà un registre municipal, des décisions d’approbation, le dépôt privé de documents, des QR codes signés, des inspections policières, des notifications, des tâches Celery, des agents Gemini et des interfaces Angular/React Native. Plusieurs composants sont toutefois partiels ou sémantiquement différents du besoin.

| Besoin | État observé |
|---|---|
| Inscription propriétaire/chauffeur/véhicule réservée à la municipalité | **Partiel** — inscription de compte publique désactivée, mais création de profils et de véhicules encore permise à certains utilisateurs propriétaires/chauffeurs. |
| Documents uploadés et validation selon le véhicule | **Partiel** — upload privé et validation présents; aucune obligation complète appliquée au moment de l’approbation et aucune matrice d’upload imposée par cible/type. |
| Badge chauffeur PDF automatique après approbation | **Absent** — les PDF existants sont des certificats/autorisations générés manuellement, pas des badges. |
| QR véhicule après approbation | **Présent, mais approbation insuffisamment conditionnée** — un QR signé est généré pour un véhicule actif approuvé, même si les justificatifs ne sont pas tous validés. |
| QR chauffeur après approbation | **Présent** — même mécanisme signé et sans données personnelles dans le jeton. |
| Contrôle policier dynamique du chauffeur, véhicule et affectation | **Partiel** — vérifie les QR, les statuts et la conformité véhicule; ne vérifie ni la conformité documentaire du chauffeur ni l’affectation en cours. |
| Détection d’expiration par Django/Celery | **Partiel** — rappels quotidiens d’échéance; pas de traitement périodique de non-conformité ni de notification dédiée aux agents municipaux. |
| Analyse Gemini des non-conformités | **Absent comme flux métier** — agents Gemini existants d’assistance, d’analyse de métadonnées et d’indices de doublons; aucune analyse dédiée de dossiers non conformes. |
| Notifications, suivi, contact, restriction et régularisation | **Partiel** — notifications et signalements manuels existent; pas de dossier de suivi, journal de contact ni cycle de régularisation. |
| Signalements dans la navbar Angular | **À déplacer** — l’interface des signalements existe dans l’onglet « Registre », pas comme entrée de navigation indépendante. |
| Intégration Angular et React Native | **Partiel** — Angular couvre le registre et les signalements; React Native couvre le contrôle policier, mais n’envoie pas les signalements alors que le backend accepte leur synchronisation. |

## Architecture existante inspectée

Les huit modules métier examinés sont `accounts`, `registry`, `control`, `mobility`, `analytics`, `notifications`, `ai_agents` et `core`. L’application Django `projects` est aussi installée, mais ses modèles et vues de projets ne participent pas aux flux Mobi’501 audités.

- **`accounts`** — `User` UUID et rôles (`OWNER`, `DRIVER`, `MUNICIPAL_AGENT`, `POLICE`, `DECISION_MAKER`, `ADMIN`); JWT, connexion, réinitialisation de mot de passe, permissions et administration des comptes. `POST /auth/register/` répond 403. `AdminUserSerializer` crée uniquement des comptes `ADMIN`; il n’existe pas d’API municipale dédiée à la création d’un compte de propriétaire/chauffeur.
- **`registry`** — modèles `Owner`, `Driver`, `Vehicle`, `Document`, `Assignment`, `ValidationAudit`, QR/document générés et audit. API CRUD filtrées par rôle, dépôt privé, validation municipale et contrôles de conformité dans `services.py`.
- **`control`** — modèles `QRCode`, `Inspection`, `AuthorityReport`, preuves privées et audits; QR Ed25519, vérification publique, inspections en ligne/hors ligne et workflow manuel des signalements.
- **`mobility`** — modèles `Shift` et `TrafficCount`; début/fin de service et comptages géolocalisés. Le démarrage d’un service utilise `registry.services.verify_assignment`.
- **`analytics`** — calculs, sans modèle propre, à partir de Registry, Control et Mobility; tableaux de bord, statistiques, anomalies déterministes et simulation arithmétique.
- **`notifications`** — notifications utilisateur idempotentes, événements métier et rappels Celery d’échéance.
- **`ai_agents`** — `AgentRun`, appel Gemini via `google-genai`, outils en lecture seule, exécutions synchrones et rapports Analytics asynchrones.
- **`core`** — événements différés après commit, gestion d’erreurs, santé, schéma API et pagination.

Les permissions de rôle sont définies par module et le filtrage des objets repose aussi sur les selectors/services. Les URL de ces modules sont incluses sous `/api/v1/` dans `backend/config/urls.py`.

## État détaillé par fonctionnalité

### 1. Inscription et création municipale

`accounts.api.RegisterView` et `accounts.services.register_user` interdisent la création publique de comptes. Les tests de `accounts/test_api.py` confirment ce comportement.

Cela ne garantit toutefois pas une création exclusivement municipale des profils :

- `registry.api.OwnerListCreateView` et `DriverListCreateView` autorisent aussi les rôles `OWNER` et `DRIVER` en écriture.
- `create_municipal_profile()` autorise explicitement un propriétaire/chauffeur connecté à créer son propre profil. `registry/test_municipal_enrollment.py::test_municipal_profile_creation_duplicates_and_permissions` confirme ce cas.
- `VehicleListCreateView` et `create_vehicle()` autorisent le propriétaire à créer un véhicule qui lui appartient.
- Les routes municipales créent un dossier avec ou sans compte; l’association à `user_id` nécessite un compte correspondant déjà existant. L’API actuelle ne fournit pas le parcours de provisionnement de ces comptes.
- L’interface Angular propose la création des profils et véhicules dans le registre, mais son guard et ses actions de validation sont réservés au rôle `ADMIN`, alors que le backend autorise également `MUNICIPAL_AGENT`.

**À modifier :** permissions d’écriture API et services (ne pas compter sur le seul frontend), politique de création/association du compte, formulaires Angular, et tests des rôles. Décider si « administrateur municipal » désigne `ADMIN` seulement ou inclut `MUNICIPAL_AGENT`; le backend actuel distingue les deux.

### 2. Documents requis et approbation

`registry.Document` possède déjà une cible exclusive propriétaire/véhicule/chauffeur, un type, `expires_on`, fichier, statut et auteur de l’upload. Le stockage est privé (`registry/storage.py`), les fichiers sont limités à 5 Mo et contrôlés par signature binaire, et les API de dépôt/consultation sont présentes.

Les règles actuellement codées dans `get_compliance_status()` et `get_driver_compliance_status()` sont :

- **Tuk-tuk :** carte grise, patente, carte violette, visite technique, conformité, assurance, licences provisoires 1 et 2, autorisation d’exploitation.
- **Cyclo-pousse :** vignette.
- **Chauffeur :** pièce d’identité; certificat de capacité également pour un tuk-tuk.

Ce sont les règles du code et des tests actuels, pas une validation métier indépendante de leur exhaustivité. Le permis de conduire existe comme type et sert notamment de justificatif à l’émission actuelle du certificat, mais n’est pas requis par `get_driver_compliance_status()`.

Écarts constatés :

- `DocumentCreateSerializer` accepte tout type sur toute cible; aucune matrice d’upload n’interdit, par exemple, un type inadapté à un véhicule ou à un chauffeur.
- `validate_registry_object()` refuse l’approbation d’un document déjà expiré, mais l’approbation d’un profil ou véhicule ne vérifie pas que tous les documents requis existent et sont approuvés.
- Les contrôles de conformité calculent les documents requis à la lecture; ils ne constituent pas une barrière d’approbation.
- Pour un tuk-tuk, un titre `IssuedDocument` d’autorisation valide peut actuellement faire retourner « conforme » sans exiger les autres documents. Ce contournement doit disparaître si toutes les pièces obligatoires doivent être fournies par upload.
- Le certificat de capacité et l’autorisation d’exploitation sont déjà des types de `Document` uploadables, mais aussi des types de `IssuedDocument` générés par le système. Cette double représentation est incompatible avec la règle métier exprimée.
- Les documents approuvés ne peuvent plus être modifiés; un document en attente peut l’être. Il faudra définir le remplacement/renouvellement d’une pièce expirée sans effacer l’audit.
- `emit_validation()` ne gère pas correctement une pièce attachée directement à un propriétaire : pour une cible `owner`, il tente d’accéder au chauffeur absent. La validation d’un tel document peut échouer dans la transaction. Le handler de notification document fait également l’hypothèse véhicule/chauffeur. À corriger si les documents propriétaires sont utilisés.

### 3. Badge chauffeur et QR

**Badge chauffeur : non implémenté.** Aucun modèle ni gabarit de badge personnalisé avec photo du chauffeur, date d’expiration du certificat uploadé et QR du chauffeur n’a été trouvé.

Le mécanisme PDF existant (`registry.IssuedDocument`, `issued_document_pdf.py`, `tasks.py`) génère plutôt des PDF de **certificat de capacité** ou d’**autorisation d’exploitation**, avec template et durée de validité paramétrés. L’émission est une action municipale explicite sur `/issued-documents/issue/`, pas une conséquence de l’approbation du chauffeur. La date d’expiration produite vient de `CertificateTemplate.validity_days`, et le PDF contient un QR de vérification du document émis. Ces deux types de titres ne doivent pas être générés automatiquement selon la demande.

**QR chauffeur et véhicule : partiellement implémentés.** L’approbation d’un chauffeur ou véhicule appelle `issue_qr_if_missing()`. Les QR sont des jetons Ed25519 contenant des identifiants/type/date, sans données personnelles, révocables et idempotents. Le SVG est rendu par les routes `.../qr/image/`; un QR actif peut aussi être émis manuellement sur `POST /drivers/{id}/qr/` ou `POST /vehicles/{id}/qr/`.

L’approbation actuelle ne vérifie pas le jeu complet de pièces requises avant de rendre le profil actif et d’émettre le QR. Le badge devra employer le QR chauffeur existant (ou un token dédié explicitement conçu pour cette vérification), sans réintroduire certificat ou autorisation générés.

### 4. Contrôle policier dynamique

`POST /api/v1/qr/verify/` et `POST /api/v1/inspections/` réutilisent `control.services._verify_tokens()`. Les QR sont authentifiés, leur révocation et les statuts du chauffeur/véhicule sont pris en compte; la conformité véhicule est calculée côté serveur au moment du contrôle.

**Manques vérifiés dans le chemin réellement appelé :**

- `_verify_tokens()` n’appelle pas `registry.services.verify_assignment()` et n’exige donc pas d’affectation active chauffeur-véhicule.
- Il ne vérifie pas les documents du chauffeur ni le certificat de capacité uploadé.
- Le contrôle n’enregistre pas d’identifiant d’affectation. `control/test_api.py::test_verify_revoked_inactive_without_assignment_requirement` vérifie explicitement que l’absence ou l’expiration d’affectation ne rend pas le contrôle non conforme.
- La fonction réutilisable `verify_assignment()` sait déjà contrôler l’affectation et, sur ce chemin-là, les justificatifs du chauffeur adaptés au type de véhicule. `mobility.start_shift()` s’en sert; le contrôle policier ne le fait pas.
- `sync_pull()` fournit les statuts, la conformité véhicule, les affectations, les QR révoqués et les clés publiques. Le client hors ligne vérifie les signatures, l’état du véhicule et les statuts, mais ne calcule pas la conformité documentaire du chauffeur ni l’affectation active.
- Le contrôle hors ligne doit rester explicitement marqué inconnu lorsque le cache est trop ancien; sa fraîcheur et les divergences avec le calcul serveur sont des risques à tester.

Une évolution doit utiliser une seule règle métier de conformité pour la vérification en ligne, l’inspection persistée, le snapshot mobile et le contrôle hors ligne.

### 5. Expiration, notifications et conformité

`get_expiring_documents()` trouve les documents actifs expirant dans une fenêtre; `notifications.tasks.send_daily_expiry_reminders` est planifiée à 07:00 (`Indian/Antananarivo`). Les rappels ciblent les dates 30, 7, 1 et 0 jours et sont dédupliqués. Des rappels analogues existent pour les `IssuedDocument`.

Cela ne réalise pas la détection administrative demandée :

- pas de tâche périodique enregistrant les pièces passées à expiration ou créant des cas de non-conformité;
- le statut d’un `Document` expiré n’est pas basculé : l’expiration est recalculée par comparaison de `expires_on` lors des contrôles;
- les rappels sont envoyés au propriétaire/chauffeur bénéficiaire, pas aux agents municipaux chargés du suivi;
- aucune alerte dédiée n’est émise lors de la non-conformité d’un profil ou de son association.

### 6. Gemini

La dépendance `google-genai` et la configuration `GEMINI_KEY` / `GEMINI_MODEL` sont présentes. Le provider applique des budgets, des tentatives bornées, une sortie JSON contrainte et un traitement explicite des erreurs.

Les agents existants sont `MobiAssistant`, `MobiVerify`, `MobiFraud`, `MobiPulse` et `MobiAdvisor` :

- `MobiVerify` reçoit l’identifiant d’un document et analyse ses **métadonnées**; il ne lit pas le PDF (`ai_agents/tools.py` et `AgentVerifyView`).
- `MobiFraud` explique des indices déterministes de doublons, sans conclure à une fraude.
- Les autres agents traitent des agrégats, de la mobilité et une simulation arithmétique.
- Les agents sont réservés aux rôles municipaux et leurs outils métier sont en lecture seule.

Aucun agent n’examine une file de chauffeurs/véhicules non conformes pour produire une analyse contextualisée. Une future analyse Gemini doit rester consultative, issue de données autorisées, et ne jamais décider seule d’une restriction ou d’une régularisation.

### 7. Suivi administratif et régularisation

`Notification` couvre la réception, la lecture et le dédoublonnage des notifications. Les événements pris en charge incluent validation/rejet de document, affectation, inspection, anomalies, rapport et titres générés.

Le modèle `AuthorityReport` couvre un signalement policier avec preuves privées, prise en charge municipale et décision humaine. Le test `test_authority_report_manual_workflow_never_sanctions_automatically` confirme qu’une décision de signalement ne modifie pas le statut de la cible.

Le registre permet actuellement de suspendre/désactiver un propriétaire, chauffeur ou véhicule avec motif et audit. Il n’existe pas de workflow de dossier de non-conformité comprenant responsable, historique de contact, échéance de régularisation, pièces attendues et résolution. La validation normale ne fait passer que les objets `PENDING` à `ACTIVE` ou `REJECTED`; aucun endpoint de réactivation d’un objet suspendu n’a été identifié.

### 8. Angular

Angular dispose des routes `/registre`, `/notifications` et d’une page de registre couvrant propriétaires, chauffeurs, véhicules, documents, affectations, titres émis et signalements. Le service `RegistryApiService` utilise les endpoints existants; les signalements sont pris en charge et décidés depuis `registry-page`.

Les signalements ne sont pas dans la navbar : ils sont l’onglet `reports` de `registry-page.html`. Le déplacement demandé implique une route/page dédiée et une entrée dans `user-shell.html`, avec adaptation de `app.routes.ts` et des tests.

La page comporte actuellement un formulaire « Émettre un titre » pour les certificats/autorisations générés; il devra être remplacé par le téléchargement des documents officiels fournis, et par la visualisation/téléchargement du badge généré. Les gardes UI ne donnent accès qu’à `ADMIN`, contrairement aux écritures backend ouvertes aussi à `MUNICIPAL_AGENT`.

### 9. React Native

L’application Expo est principalement un client de contrôle policier : login, double scan, vérification serveur/hors ligne, inspections, queue locale SQLite, synchronisation, comptages et notifications.

Le backend accepte déjà les inspections **et** rapports dans `/api/v1/sync/push/`; cependant `mobile/src/controlService.ts` n’envoie que `items` (inspections). `ScanResultScreen` expose un callback optionnel `onReport`, mais `mobile/App.tsx` ne le fournit pas. Aucun appel mobile `authority-reports` n’a été trouvé. Il faut donc ajouter le formulaire de signalement, sa file locale/idempotence, l’upload éventuel des preuves et le traitement des résultats de synchronisation.

L’application mobile n’implémente pas actuellement les parcours municipaux de création de dossiers, d’upload documentaire, de badge ou de régularisation.

## API existantes à réutiliser

| API | Utilisation actuelle / évolution |
|---|---|
| `POST /api/v1/owners/`, `POST /drivers/`, `POST /vehicles/` | Création existante; durcir l’autorisation aux seuls rôles municipaux et intégrer le provisionnement/association du compte si nécessaire. |
| `GET/PATCH /owners/{id}/`, `/drivers/{id}/`, `/vehicles/{id}/` | Consultation et mises à jour filtrées; conserver les règles de propriété et auditer les changements municipaux. |
| `POST /api/v1/documents/`, `PATCH /documents/{id}/`, `GET /documents/{id}/file/` | Upload, modification limitée aux pièces en attente et téléchargement privé; réutiliser pour certificat de capacité et autorisation d’exploitation uploadés. |
| `POST /api/v1/{owners,drivers,vehicles,documents}/{id}/validate/` | Décision auditée existante; ajouter les préconditions de documents obligatoires à l’approbation du véhicule/chauffeur et traiter la cible propriétaire. |
| `GET/POST /api/v1/{vehicles,drivers}/{id}/qr/`, `GET .../qr/image/` | Lecture/émission/rendu des QR signés; garder l’émission post-approbation et empêcher une approbation prématurée. |
| `POST /api/v1/qr/verify/`, `POST /api/v1/inspections/` | Point d’entrée du contrôle policier; compléter par conformité chauffeur et affectation active. |
| `GET /api/v1/sync/pull/`, `POST /api/v1/sync/push/` | Synchronisation mobile; le backend supporte déjà le tableau `reports`, le client ne l’utilise pas encore. |
| `/api/v1/authority-reports/`, `/{id}/take/`, `/{id}/decision/`, `/{id}/evidence/` | Workflow de signalement à réutiliser pour le traitement humain; ce n’est pas un dossier de conformité ni un mécanisme de sanction. |
| `/api/v1/notifications/`, `/unread-count/`, `/read/`, `/read-all/` | Infrastructure de notifications à étendre pour les alertes et dossiers administratifs. |
| `/api/v1/ai/*` | Historique et exécutions Gemini existants; ajouter une capacité d’analyse dédiée sans mutation métier. |
| `/api/v1/analytics/*` | Réutilisable pour agrégats/anomalies, mais pas comme source unique d’état ou de décision administrative. |

## Nouvelles API nécessaires ou évolution de contrat

1. **Provisionnement municipal d’un compte propriétaire/chauffeur** si les profils doivent disposer d’un accès de connexion. Il n’existe pas d’endpoint actuel créant ces rôles; le endpoint admin existant ne crée que des administrateurs.
2. **Contrat de lecture des exigences documentaires**, uniquement si Angular/mobile doivent construire dynamiquement leurs formulaires selon le type de véhicule; à défaut, exposer explicitement la matrice dans l’API/schema existant.
3. **Consultation/téléchargement du badge chauffeur** (et éventuelle relance contrôlée de génération), avec autorisation bénéficiaire/municipale et fichier privé. Le téléchargement de `IssuedDocument` ne représente pas ce badge.
4. **API de dossiers de non-conformité** : liste/filtrage, détail, prise en charge, journal de contact, restriction, demande de régularisation et clôture/réactivation auditée.
5. **Analyse Gemini de conformité**, probablement asynchrone comme le rapport existant, avec résultat, sources, limites et statut consultatifs.
6. **Évolution de `sync/pull`** pour fournir les éléments nécessaires à la vérification hors ligne du chauffeur et de son affectation. `sync/push` backend n’a pas besoin d’une nouvelle structure de rapport, mais le client mobile doit l’utiliser.
7. **Pas de nouvelle API QR nécessaire identifiée**; compléter la vérification existante et le contrat du résultat d’inspection. Un endpoint de remplacement/révocation de QR est déjà disponible.

Les routes finales, leurs rôles exacts et le format du dossier administratif restent à spécifier avant développement.

## Fichiers à modifier

### Backend

- **Comptes et droits :** `backend/apps/accounts/models.py`, `services.py`, `serializers.py`, `api.py`, `api_urls.py`, `permissions.py`; éventuellement migration `accounts`.
- **Inscription, justificatifs, approbation, conformité et badge :** `backend/apps/registry/models.py`, `services.py`, `serializers.py`, `api.py`, `urls.py`, `selectors.py`, `permissions.py`, `storage.py`, `events.py`, `tasks.py`, `issued_document_pdf.py`, templates sous `registry/issued_documents/`, `admin.py`, tests `test_api.py`, `test_municipal_enrollment.py`, `test_issued_documents.py`, `test_regressions.py`; nouvelles migrations `registry`.
- **Vérification policière et cache mobile :** `backend/apps/control/services.py`, `api.py`, `serializers.py`, `models.py`, `urls.py`, tests `test_api.py`; migration `control` seulement si les résultats/associations doivent être persistés en nouveaux champs.
- **Dossiers administratifs et notifications :** `backend/apps/notifications/models.py`, `services.py`, `event_handlers.py`, `tasks.py`, `api.py`, `serializers.py`, `urls.py`, tests `test_api.py`; modèles/API métier vraisemblablement dans un module à choisir, migration correspondante.
- **IA :** `backend/apps/ai_agents/models.py`, `services.py`, `tools.py`, `provider.py`, `api.py`, `serializers.py`, `urls.py`, `tasks.py`, tests `test_api.py`; réutiliser les permissions et le cycle `AgentRun`.
- **Contrats transverses :** `backend/config/settings.py` et `backend/config/celery.py` pour tâches/périodicité; `backend/contracts/openapi.yaml` si ce contrat versionné doit rester synchronisé.
- **Mobility/Analytics :** `backend/apps/mobility/services.py` et tests si la règle réutilisée par `start_shift()` évolue; `backend/apps/analytics/services.py`, serializers et tests si les métriques doivent refléter la conformité/dossiers mis à jour.

### Frontends

- **Angular :** `web/src/app/app.routes.ts`, `features/users/components/user-shell/user-shell.ts` et `.html`/`.css`, `features/users/registry-page/registry-page.ts`/`.html`/`.css`/`.spec.ts`, `core/admin/registry-api.service.ts`, `registry-api.models.ts`, guard/permissions UI et tests de routes/nav.
- **React Native :** `mobile/App.tsx`, `src/ScanResultScreen.tsx`, `src/domain.ts`, `src/controlService.ts`, `src/policeService.ts`, `src/offlineVerification.ts`, `src/offlineStore.ts`, écrans/formulaires de signalement et tests à ajouter.

## Modèles à compléter ou ajouter

- **Existant à compléter :** `Document` et règles métier associées pour valider l’association type-document/cible, le type véhicule, l’expiration et l’ensemble des pièces obligatoires. Les champs upload/statut/date existent déjà.
- **Badge :** ajouter une entité de badge chauffeur (ou une ressource dédiée équivalente) qui référence le chauffeur et le document uploadé de capacité approuvé, stocke le PDF privé, checksum/état de génération et dates utiles. Ne pas réutiliser `IssuedDocument` pour générer un certificat de capacité.
- **Non-conformité :** ajouter un dossier/cas administratif avec cible, raisons documentées, statut, responsable, échéances, actions de contact, restriction et résolution/réactivation; conserver un audit immuable. `AuthorityReport` est centré sur le signalement policier et ne couvre pas ce cycle.
- **Inspection :** envisager la persistance de l’affectation vérifiée et du verdict détaillé (ou d’un snapshot de motifs) pour rendre les contrôles historiques explicables; le modèle a déjà `result`, `reason_codes`, timestamps et identifiants de QR.
- **Notification :** compléter les types/événements et destinataires pour les alertes municipales de non-conformité. La table actuelle suffit probablement pour les notifications simples, pas pour l’historique de contact/régularisation.
- **AI :** `AgentRun` stocke déjà statut, résultat, sources, limites et données de requête; un agent supplémentaire peut probablement réutiliser ce modèle.
- **Ne pas supprimer les données existantes** d’`IssuedDocument`, ses vérifications signées ou fichiers historiques sans stratégie de compatibilité et de conservation.

## Migrations à prévoir

Migrations présentes au moment de l’audit : `accounts` 0001–0002, `registry` 0001–0006, `control` 0001–0002, `mobility` 0001–0002, `notifications` 0001–0002 et `ai_agents` 0001. `analytics` et `core` n’ont pas de migration propre (aucun modèle métier persistant déclaré dans ces apps).

Migrations fonctionnelles probables, à confirmer après choix du schéma :

- `registry` : modèle de badge et champs d’état/checksum/tentatives si le badge est persisté; éventuelles contraintes ou configuration versionnée des exigences documentaires.
- `registry`/app de conformité : nouvelles tables de cas, actions/contact et audit de restriction/régularisation.
- `accounts` : seulement si le provisionnement/invitation de compte requiert de nouveaux champs ou une table; le rôle existe déjà.
- `control` : seulement si l’inspection doit enregistrer l’affectation vérifiée ou un snapshot ajouté; les motifs et le résultat existent déjà.
- `notifications` : probablement aucune migration pour ajouter seulement des valeurs de choix, sauf contraintes/champs/table supplémentaires.
- `ai_agents` : probablement aucune migration pour un nouvel identifiant d’agent dans `choices`; migration si la nouvelle exécution exige un stockage distinct.

Prévoir des migrations additives et une phase de compatibilité pour les titres générés déjà en base. Les générateurs, tâches Celery et routes `IssuedDocument` ne doivent plus fabriquer certificat de capacité ou autorisation d’exploitation pour les nouvelles approbations; les documents correspondants doivent venir de `Document.file`.

## Dépendances techniques observées

- Django 6.1, DRF, JWT et PostgreSQL/PostGIS (`backend/requirements.txt`, `config/settings.py`).
- Celery + Redis et Celery Beat; périodicité actuelle : rappels d’échéance quotidiens et réconciliation de génération PDF chaque minute.
- Stockage privé local pour justificatifs, photos, preuves et PDFs; signatures de fichiers contrôlées dans `registry/storage.py`.
- WeasyPrint pour le PDF, `segno` pour les QR, `cryptography`/Ed25519 pour les jetons sécurisés. Ces dépendances servent déjà à la génération actuelle et aux QR.
- Gemini via `google-genai`; clés/modèle configurés par environnement. L’analyse IA dépend de données structurées du registre, pas de l’envoi automatique des pièces justificatives.
- Angular 22 et client QR `qrcode`; Expo/React Native avec caméra, SQLite et vérification Ed25519 hors ligne.

## Risques de régression et dépendances

1. **Ordre d’approbation :** aujourd’hui validation du profil → statut actif → QR; la génération du badge doit être déclenchée après validation des pièces requises, et rester idempotente/rejouable en cas d’échec Celery.
2. **Modèle de titres actuel :** endpoints `/issued-documents/issue|renew|verify`, modèle, templates, tâches, notifications, tests et UI sont dédiés à des certificats/autorisations générés. Les retirer brutalement casserait l’historique et l’API Angular; les conserver comme flux actif contredirait la règle « upload uniquement ».
3. **Règle unique de conformité :** `verify_assignment()` sert à Mobility, mais pas à Control; modifier ce service peut affecter le démarrage de service. Centraliser puis faire converger backend, inspection et client hors ligne.
4. **État historique :** le verdict d’inspection est stocké, mais ne reflète pas un identifiant d’affectation validé. Toute modification du calcul doit préserver la reproductibilité et l’audit des inspections passées.
5. **Upload et fichiers privés :** ne pas exposer de lien média direct; conserver contrôle de type/taille, autorisations objet et nettoyage en cas d’échec DB/tâche.
6. **Notifications différées :** événements transmis après commit à Celery; vérifier le routage pour les pièces propriétaires, profils sans utilisateur lié et bénéficiaires inactifs.
7. **Suspension/régularisation :** une réactivation doit être explicite, autorisée et auditée; la simple confirmation d’un signalement ne sanctionne pas actuellement, comportement couvert par test.
8. **Offline mobile :** étendre le snapshot sans exposer de données inutiles; conserver la validation des signatures, révocations, durée maximale de cache, idempotence client et retour `UNKNOWN` pour cache expiré.
9. **Rôles UI/API :** Angular est `ADMIN`-only tandis que plusieurs API acceptent aussi `MUNICIPAL_AGENT`. Une politique métier non alignée créerait des écrans inaccessibles ou des décisions disponibles uniquement par API.
10. **Compatibilité contractuelle :** modifier les serializers DRF implique les types Angular/React Native et le schéma OpenAPI; les payloads de synchronisation doivent rester compatibles avec les contrôles déjà en queue.
11. **Données et consentement :** photo personnelle et documents d’identité doivent rester privés; le QR badge ne devrait contenir aucune donnée personnelle lisible directement.

## Tests à réaliser

- **Permissions/inscription :** appels anonymes, propriétaire/chauffeur, agent municipal, décideur et admin sur la création de comptes, profils et véhicules; tentatives directes API; association au compte et doublons.
- **Documents :** matrice par type de véhicule et cible, pièces manquantes, upload obligatoire, format/taille/signature, expiration à la date courante, rejet, remplacement/renouvellement et accès au stockage privé.
- **Approbation/génération :** approbation refusée avec pièces manquantes ou non approuvées; absence de génération de certificat/autorisation; badge après approbation seulement; contenu PDF, photo, expiration du document uploadé, QR signé, intégrité, accès, idempotence, reprise/échec Celery et événements.
- **QR véhicule/chauffeur :** émission automatique unique après approbation, émission manuelle autorisée/interdite selon statut, révocation, rotation de clés, absence de PII dans les jetons et rendu QR.
- **Contrôle policier :** signatures incorrectes, QR inconnu/révoqué, véhicule/chauffeur suspendu, chaque document absent/en attente/rejeté/expiré, certificat de capacité uploadé, affectation absente/future/expirée/active et cohérence de l’historique.
- **Expiration/Celery :** bornes 30/7/1/0 et fuseau local, tâche réexécutée sans doublons, détection après passage de date, création/résolution de cas et notification des bons agents/profils.
- **Gemini :** permission, données sources exactes, réponse invalide/timeout/quota, limites et retries; preuve que le modèle ne sanctionne ni ne modifie les dossiers et que les fichiers privés ne lui sont pas transmis sans exigence explicite.
- **Cas administratifs :** prise en charge concurrente, historique contact, notification, restriction, refus de régularisation, réception des pièces corrigées, réactivation auditée et droits d’accès.
- **Angular :** route/entrée navbar signalements, deep link, filtres/actions et erreurs; formulaires conditionnels par type; comptes `ADMIN`/`MUNICIPAL_AGENT`; régression des tests existants `registry-page.spec.ts` et routes.
- **React Native :** contrôle online/offline avec conformité chauffeur/affectation, expiration du cache, queue locale de signalements et preuves, synchronisation/idempotence/conflits/reprise réseau.

Tests existants consultés : `accounts/test_api.py`; `registry/test_api.py`, `test_municipal_enrollment.py`, `test_issued_documents.py`, `test_regressions.py`; `control/test_api.py`; `notifications/test_api.py`; `ai_agents/test_api.py`; `analytics/test_api.py`; `mobility/test_api.py`; tests Angular de Registry/dashboard/routes. **Les tests n’ont pas été exécutés pendant cet audit.**

## Ordre d’implémentation recommandé

1. **Décider le périmètre des rôles** « administrateur municipal », la matrice légale exacte des pièces et la politique de compte propriétaire/chauffeur.
2. **Verrouiller les créations côté backend** (comptes, profils, véhicules); définir l’invitation/association au compte et aligner la politique Angular.
3. **Formaliser les règles documents** par type de véhicule et cible; appliquer les préconditions à l’upload et surtout à l’approbation, corriger la validation des pièces propriétaire et supprimer le contournement « autorisation générée = conformité ».
4. **Traiter la compatibilité des titres générés existants** : conserver l’historique, cesser la génération des certificats/autorisations, et faire servir ces titres par upload seulement.
5. **Ajouter le badge chauffeur** après validation conforme : PDF privé idempotent, données autorisées, photo, QR chauffeur sécurisé, date d’expiration lue du certificat uploadé, tâche de reprise et API de consultation.
6. **Conserver/fiabiliser le QR véhicule post-approbation** et rendre cette approbation dépendante des documents exigés.
7. **Unifier la conformité** chauffeur/véhicule/affectation; réutiliser cette règle dans Control et étendre les résultats d’inspection et le snapshot hors ligne.
8. **Ajouter la détection périodique d’expiration** et les événements de non-conformité idempotents; vérifier les rappels existants et adresser les destinataires administratifs concernés.
9. **Créer le cycle de suivi administratif** (cas, contacts, restrictions et régularisation) avec audit; conserver le workflow de signalement séparé et humain.
10. **Ajouter l’analyse Gemini consultative** sur les dossiers stabilisés, avec sources et limites, sans décision automatique.
11. **Intégrer Angular** : workflows documentaires/badge et page de signalements dédiée dans la navbar.
12. **Intégrer React Native** : vérification conforme en cache, déclaration de signalement et synchronisation offline complète.
13. **Exécuter les migrations progressivement**, vérifier les données historiques et le schéma API, puis lancer les tests ciblés backend/frontend et les contrôles de non-régression.
