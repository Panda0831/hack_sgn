# Mobi'501 — Plan de développement backend optimisé

**Version 2.0 | Hackathon Smart Mobility 501 | 48 heures**

## 1. Objectif et architecture

Construire rapidement un backend fonctionnel pour le registre municipal des tuk-tuk et cyclo-pousse de Toamasina, le contrôle réglementaire, les notifications et l'aide à la décision. Adopter un monolithe modulaire Django, organisé par domaine métier, avec Contract-First Development, Service Layer et intégration continue. Une seule base PostgreSQL/PostGIS par environnement ; aucun microservice ni entraînement ML.

Stack : Django REST Framework, JWT, PostgreSQL/PostGIS, GeoDjango, Redis, Celery Worker/Beat, Google Gemini API (`google-genai`), OpenAPI/Swagger, pytest-django, Ruff, GitHub Actions et Docker Compose. Clients : Angular et React Native/Expo.

## 2. Modules et branches

| Module        | Branche initiale        | Responsabilité                                                              | Dépendances directes        |
| ------------- | ----------------------- | --------------------------------------------------------------------------- | --------------------------- |
| core          | `feature/core`          | Configuration, Docker, conventions, contrats, erreurs, CI                   | Aucune                      |
| accounts      | `feature/accounts`      | Utilisateurs, JWT, rôles, permissions                                       | core                        |
| registry      | `feature/registry`      | Propriétaires, chauffeurs, véhicules, documents, associations et validation | accounts                    |
| control       | `feature/control`       | QR signés, inspections, vérification et synchronisation                     | accounts, registry          |
| mobility      | `feature/mobility`      | Smart Relève, Mobility Pulse, comptages géolocalisés                        | accounts, registry          |
| analytics     | `feature/analytics`     | Statistiques, cartes, anomalies, scénarios de quotas                        | registry, control, mobility |
| notifications | `feature/notifications` | Alertes internes, rappels et historique                                     | accounts, registry          |
| ai_agents     | `feature/ai_agents`     | Agents Gemini, outils autorisés, rapports                                   | registry, analytics         |

Les dépendances ci-dessus concernent les interfaces métier ; core est un socle transversal. Les notifications consomment aussi les événements des autres domaines sans imposer de dépendance inverse. Les agents IA ne sont jamais requis pour le fonctionnement du registre ou du contrôle.

```mermaid
graph TD
 core --> accounts
 accounts --> registry
 accounts --> control
 accounts --> mobility
 accounts --> notifications
 registry --> control
 registry --> mobility
 registry --> notifications
 registry --> analytics
 control --> analytics
 mobility --> analytics
 registry --> ai_agents
 analytics --> ai_agents
```

## 3. Organisation du dépôt

```text
mobi501/
├── backend/
│   ├── config/              # settings, urls, celery
│   ├── apps/
│   │   ├── core/
│   │   ├── accounts/
│   │   ├── registry/
│   │   ├── control/
│   │   ├── mobility/
│   │   ├── analytics/
│   │   ├── notifications/
│   │   └── ai_agents/
│   ├── contracts/           # OpenAPI, DTO, exemples JSON
│   ├── fixtures/
│   ├── tests/               # tests transversaux
│   ├── manage.py
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/
├── mobile/
├── .github/workflows/ci.yml
├── docker-compose.yml
├── .env.example
└── BACKEND_DEVELOPMENT_PLAN.md
```

Chaque application possède `apps.py`, `models.py` (ou un package models), `serializers.py`, `services.py`, `selectors.py`, `views.py`, `permissions.py`, `urls.py`, `admin.py`, `migrations/` et `tests/` selon ses besoins. Ne pas créer de couches vides inutiles. Les tâches Celery sont dans `tasks.py`.

Flux : View → Serializer → Service → ORM → PostgreSQL. Les selectors centralisent les lectures complexes. Les services portent les écritures, transactions et règles métier. Les modules consomment des interfaces publiques, sans modifier directement les données appartenant à un autre module.

## 4. Fiches de développement

### 4.1 Core — H0 à H4

- Initialiser Django, Docker Compose (backend, frontend, db, redis, worker, beat), GeoDjango, DRF, JWT, Swagger, configuration `.env` et CI.
- Précréer les applications, leurs AppConfig et routes ; définir les conventions UUID, UTC, erreurs, pagination et tests.
- Préparer les contrats communs, fixtures fictives et interfaces de services ; attribuer un responsable des fichiers partagés.
- Livrable : démarrage Docker, `/api/v1/health/`, schéma OpenAPI, CI verte et base PostGIS accessible.

### 4.2 Accounts — H2 à H9

- Modèle utilisateur personnalisé défini avant la première migration ; `AUTH_USER_MODEL` stable.
- Rôles : propriétaire, chauffeur, agent municipal, police, décideur, administrateur. Les rôles privilégiés ne sont jamais auto-attribués.
- JWT login/refresh, inscription publique limitée, profil et permissions par rôle et objet.
- API : `POST /auth/register/`, `/auth/login/`, `/auth/refresh/`, `GET /auth/me/`.
- Tests : authentification, refus des accès interdits et isolation entre propriétaires.

### 4.3 Registry — H4 à H18

- Modèles Owner, Driver, Vehicle, Document, Assignment. Un propriétaire possède plusieurs véhicules ; un chauffeur peut conduire plusieurs véhicules, et inversement, via associations datées.
- Dossiers et pièces justificatives, validation municipale, statuts, échéances, détection déterministe des doublons.
- API : `/owners/`, `/drivers/`, `/vehicles/`, `/documents/`, `/assignments/`, actions de validation réservées aux agents.
- Services publics : `get_vehicle_snapshot`, `get_driver_snapshot`, `verify_assignment`, `get_compliance_status`, `find_duplicate_records`, `get_expiring_documents`.
- Tests : association multiple, expiration, validation, unicité et droits du propriétaire.

### 4.4 Control — H4 à H25

- QR distincts pour véhicule et chauffeur, signés asymétriquement, sans données personnelles ; émission après validation municipale, révocation et rotation des clés.
- Vérifier les deux identités, documents et association ; enregistrer inspection, agent, date, position et résultat.
- Synchronisation mobile : cache minimal autorisé, date de dernière synchronisation, UUID client unique et traitement idempotent. Un dossier absent ou trop ancien est « à vérifier », jamais automatiquement conforme.
- API : `/qr/verify/`, `/vehicles/{id}/qr/`, `/drivers/{id}/qr/`, `/inspections/`, `/sync/pull/`, `/sync/push/`.
- Tests : QR falsifié/révoqué, association invalide, rejeu de synchronisation, droits police.

### 4.5 Mobility — H4 à H27

- Smart Relève : début/fin de service facultatifs, historique, signalement de chevauchements ; absence de déclaration non sanctionnée automatiquement.
- Mobility Pulse : comptages express par type, durée, lieu, heure et agent ; PostGIS SRID 4326.
- API : `/shifts/start/`, `/shifts/end/`, `/traffic-counts/`.
- Tests : durée positive, coordonnées valides, comptage non négatif, chevauchement et permissions.

### 4.6 Analytics — H10 à H33

- Indicateurs du parc, conformité, anomalies, distribution déclarée, carte des inspections et comptages distincts, scénarios de quotas calculés par Django.
- API : `/analytics/overview/`, `/analytics/heatmap/`, `/analytics/anomalies/`, `/analytics/traffic/`, `/analytics/simulation/`.
- Exposer périodes, sources, effectifs et limites. Les inspections ne représentent pas le trafic total ; ne pas déduire une saturation certaine sans données suffisantes.
- Tests : agrégats connus sur fixtures, filtres, calculs de scénarios, absence de données.

### 4.7 Notifications — H8 à H28

- Modèle Notification : destinataire, type, message, référence métier, date, lu/non lu, clé de déduplication.
- Événements : validation/refus de dossier, association, contrôle, anomalie, rapport disponible. Rappels proposés J-30, J-7, J-1 et expiration ; Celery Beat à 07 h locale.
- Événements émis après validation de la transaction (`transaction.on_commit`), traitements idempotents ; contrainte unique sur la clé de déduplication par destinataire.
- API : `GET /notifications/`, `GET /notifications/unread-count/`, `POST /notifications/{id}/read/`, `POST /notifications/read-all/`.
- Polling REST pour le MVP ; push/SMS optionnels. Aucun accès aux notifications d'autrui.
- Tests : destinataire correct, rappels sans doublons, lecture et permissions.

### 4.8 AI Agents — H12 à H37

- Fournisseur unique : Google Gemini API, SDK `google-genai`, clé et modèle configurés côté serveur. Aucun ML local.
- MobiVerify : dossiers incomplets et incohérences ; MobiFraud : explication des anomalies ; MobiPulse : interprétation des comptages ; MobiAdvisor : scénarios de quotas ; MobiAssistant : questions et rapports municipaux.
- Orchestrateur Django, prompts spécialisés, Tool Calling limité à des fonctions autorisées (statistiques, doublons, documents expirants, comptages, simulations).
- API : `/ai/chat/`, `/ai/verify/`, `/ai/fraud/`, `/ai/mobility/`, `/ai/advice/`, `/ai/report/`, `/ai/history/`.
- Exécuter les rapports longs via Celery ; limiter les délais, appels, coûts et données envoyées. Pas de SQL libre, mutation directe, sanction ou validation automatique. Utiliser des données fictives/anonymisées pour le hackathon.
- Tests : fournisseur Gemini simulé, outils interdits, panne réseau, réponse sans données inventées. Priorité MobiAssistant, MobiVerify, MobiPulse ; autres agents si le temps le permet.

## 5. Contract-First : travailler sans attendre

À H4, fusionner les contrats et le socle initial dans `develop` avant de créer les branches métier. Accounts doit fournir le modèle utilisateur initial avant les migrations dépendantes. Registry doit publier les modèles/relations minimaux et leurs migrations dès que possible, idéalement avant H8 ; les autres modules peuvent commencer avec mocks et fixtures mais leurs vraies clés étrangères nécessitent ce socle.

Conventions : préfixe `/api/v1/`, UUID, JSON snake_case, dates ISO 8601 UTC, coordonnées GeoJSON longitude/latitude, JWT Bearer, statuts HTTP standard. Fuseau d'affichage Indian/Antananarivo. Les routes des fiches sont relatives au préfixe.

Exemple de contrat véhicule (`GET /api/v1/vehicles/{id}/`) :

```json
{
  "id": "b54818b0-857a-4b48-b22a-d40f45f84219",
  "registration_number": "TM-501-0001",
  "type": "TUK_TUK",
  "owner_id": "c7808e54-1925-423f-8a39-efb2e08e0351",
  "status": "ACTIVE",
  "is_compliant": true
}
```

Contrat Python interne à stabiliser :

```python
from uuid import UUID
from typing import Literal, TypedDict

class AssignmentResult(TypedDict):
    status: Literal['VALID', 'INVALID', 'UNKNOWN']
    reason_code: str

def verify_assignment(*, vehicle_id: UUID, driver_id: UUID) -> AssignmentResult:
    ...  # Implémentation par registry ; mock dans les tests control
```

Définir aussi les signatures des selectors, codes d'erreur, événements et droits. Exemple d'événement : `document.validated` avec `event_id`, `document_id`, `recipient_id`, `occurred_at`. Un seul mécanisme de dispatch partagé, sans dépendances circulaires. Les mocks restent dans les tests ou un mode démo explicite, jamais comme validation réelle.

## 6. Git : branches courtes et intégration fréquente

`main` = démonstration stable ; `develop` = intégration. Une branche initiale par module, avec petites branches de suivi si nécessaire. Protéger main et develop, PR obligatoire, un reviewer, CI verte. Un responsable par module et un intégrateur pour config, dépendances, Docker et contrats.

```bash
git switch develop
git pull --ff-only origin develop
git switch -c feature/control
# Développer et tester
git add backend/apps/control
git commit -m "feat(control): add inspection endpoint"
git push -u origin feature/control
# Ouvrir une PR vers develop
```

Synchroniser toutes les 2–4 heures :

```bash
git fetch origin
git merge origin/develop
# Résoudre les conflits et tester avant push
```

Ne pas attendre H44 pour fusionner. Après fusion, supprimer la branche et créer une branche courte de suivi (`feature/control-offline`, par exemple). Ne pas réécrire une branche partagée ni modifier une migration déjà intégrée. En cas de migrations concurrentes, le responsable du module coordonne une migration de fusion et teste sur une base neuve et une base existante.

## 7. Environnement et CI

Chaque développeur possède sa base locale Docker ; ne pas partager une base de développement. Versionner migrations, contrats et fixtures, jamais `.env`, secrets, données réelles ou volumes. Un environnement d'intégration séparé sert à Angular et React Native. Le téléphone utilise l'IP LAN du serveur, pas localhost.

```bash
docker compose up --build -d
docker compose exec backend python manage.py check
docker compose exec backend python manage.py makemigrations --check --dry-run
docker compose exec backend python manage.py migrate
docker compose exec backend pytest
docker compose exec backend ruff check .
```

Ajouter pytest, pytest-django et Ruff aux dépendances de développement. CI GitHub Actions : installer les dépendances et bibliothèques GeoDjango, démarrer PostGIS, configurer les variables de test, exécuter les commandes ci-dessus (directement ou via Compose), bloquer les PR en échec. Mock Gemini, pas de clé réelle nécessaire pour la CI. Tester migrations sur base vide, permissions et parcours transversaux. La configuration exacte de CI dépendra du dépôt réel.

## 8. Planning et intégration

| Période | Travaux                                   | Point de contrôle                         |
| ------- | ----------------------------------------- | ----------------------------------------- |
| H0–H4   | Core, contrats, schéma, rôles             | Docker et contrats communs fusionnés      |
| H2–H9   | Accounts                                  | Auth et modèle utilisateur stable         |
| H4–H18  | Registry                                  | Dossier et association validables         |
| H4–H25  | Control                                   | QR et inspection, puis hors ligne         |
| H4–H27  | Mobility                                  | Comptage et relève                        |
| H8–H28  | Notifications                             | Alertes et rappels idempotents            |
| H10–H33 | Analytics                                 | Dashboard et scénarios                    |
| H12–H37 | Agents Gemini                             | Outils autorisés et résultats vérifiables |
| H18–H44 | Intégration et tests continus             | Parcours complet web/mobile               |
| H44–H48 | Gel des fonctionnalités, répétition, démo | Version stable sur main                   |

Ces fenêtres se chevauchent volontairement ; les travaux dépendants démarrent avec des contrats et mocks. Le planning n'implique pas huit développeurs disponibles : attribuer les modules selon l'effectif et les compétences. Si l'équipe backend est petite, regrouper accounts/registry, control/mobility et analytics/notifications/IA entre responsables, en réduisant les options avant de réduire la qualité du MVP.

## 9. Priorités et définition de terminé

P0 : authentification, registre et validation, association multiple, QR, contrôle, synchronisation minimale, comptage express, dashboard, notifications internes, au moins un agent Gemini avec outils réels. P1 : relève, autres agents, rappels avancés, anomalies et scénarios enrichis. P2 : push/SMS, raffinements non essentiels.

Pour chaque PR :

- [ ] Contrat respecté et documenté.
- [ ] Permissions et validations métier testées.
- [ ] Migrations versionnées et applicables.
- [ ] Tests du module et CI réussis.
- [ ] Aucun secret ni donnée personnelle réelle.
- [ ] Démonstration possible avec fixtures.
- [ ] Relecture et intégration dans develop.

Parcours de recette : propriétaire crée véhicule → chauffeur s'inscrit → association → mairie valide → QR émis → police contrôle les deux QR → inspection hors ligne puis synchronisation sans doublon → notification → comptage → dashboard → agent Gemini interprète les données. Vérifier également que le parcours hors IA fonctionne sans Internet externe. Prévoir une sauvegarde de démonstration et des rapports IA précédemment générés clairement datés.

## 10. Limites et décisions à confirmer
