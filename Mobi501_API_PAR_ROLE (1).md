# Mobi’501 — Catalogue des API par rôle

**Base :** `/api/v1` · **63 opérations contractuelles distinctes** · Django REST Framework / JWT

Source : `Mobi501_Kit/09_CONTRATS_API.md` (v2.1), `02_PROMPT_ACCOUNTS.md`, `03_PROMPT_REGISTRY.md`. Ce catalogue décrit le contrat prévu, pas un audit du serveur. Les restrictions détaillées du registre sont une proposition de moindre privilège lorsque le contrat est générique ; les mentions « à confirmer » ne constituent pas une autorisation acquise. Les extensions PDF et signalements sont séparées.

## 1. Accès publics et techniques

| Méthode | Endpoint | HTTP succès | Entrée | Accès |
|---|---|---:|---|---|
| GET | `/api/v1/health/` | 200 | aucun corps. | public ; 503 si DB indisponible. |
| GET | `/api/v1/schema/` | 200 | aucun corps. | équipe ; exemple abrégé, JSON OpenAPI complet généré. |
| POST | `/api/v1/auth/register/` | 201 | email,password,role OWNER ou DRIVER. | public. |
| POST | `/api/v1/auth/login/` | 200 | email,password. | public. |
| POST | `/api/v1/auth/refresh/` | 200 | refresh. | refresh valide. |

Swagger UI : `/api/docs/` (HTML, accès à vérifier). Inscription publique limitée à OWNER et DRIVER ; comptes privilégiés provisionnés par admin, sans endpoint de gestion des utilisateurs défini dans le contrat. Refresh exige un jeton refresh valide. Les six rôles utilisent login, refresh et me.

## 2. OWNER — Propriétaire — portail Angular

| Module | Méthode | Endpoint | HTTP succès | Entrée | Périmètre |
|---|---|---|---:|---|---|
| accounts | GET | `/api/v1/auth/me/` | 200 | aucun corps. | Compte courant |
| registry | GET | `/api/v1/owners/` | 200 | query page,page_size. | Profil propre |
| registry | POST | `/api/v1/owners/` | 201 | profil du compte courant. | Profil propre |
| registry | GET | `/api/v1/owners/{id}/` | 200 | aucun corps. | Profil propre |
| registry | PATCH | `/api/v1/owners/{id}/` | 200 | champs métier modifiables seulement ; statut exclu. | Profil propre |
| registry | GET | `/api/v1/drivers/` | 200 | query page,page_size. | Lecture minimale des chauffeurs associés (à confirmer) |
| registry | GET | `/api/v1/drivers/{id}/` | 200 | aucun corps. | Lecture minimale des chauffeurs associés (à confirmer) |
| registry | GET | `/api/v1/vehicles/` | 200 | query page,page_size. | Véhicules propres |
| registry | POST | `/api/v1/vehicles/` | 201 | type,registration_number,zone déclarée optionnelle. | Véhicules propres |
| registry | GET | `/api/v1/vehicles/{id}/` | 200 | aucun corps. | Véhicules propres |
| registry | PATCH | `/api/v1/vehicles/{id}/` | 200 | champs métier modifiables seulement ; statut exclu. | Véhicules propres |
| registry | GET | `/api/v1/documents/` | 200 | query page,page_size. | Documents de ses véhicules |
| registry | POST | `/api/v1/documents/` | 201 | vehicle_id ou driver_id,type,expires_on,file multipart. | Documents de ses véhicules |
| registry | GET | `/api/v1/documents/{id}/` | 200 | aucun corps. | Documents de ses véhicules |
| registry | PATCH | `/api/v1/documents/{id}/` | 200 | champs métier modifiables seulement ; statut exclu. | Documents de ses véhicules |
| registry | GET | `/api/v1/assignments/` | 200 | query page,page_size. | Associations de ses véhicules |
| registry | POST | `/api/v1/assignments/` | 201 | vehicle_id,driver_id,starts_at,ends_at optionnel. | Associations de ses véhicules |
| registry | GET | `/api/v1/assignments/{id}/` | 200 | aucun corps. | Associations de ses véhicules |
| registry | PATCH | `/api/v1/assignments/{id}/` | 200 | champs métier modifiables seulement ; statut exclu. | Associations de ses véhicules |
| control | GET | `/api/v1/vehicles/{id}/qr/` | 200 | aucun corps. | QR de son véhicule |
| mobility | POST | `/api/v1/shifts/start/` | 201 | assignment_id,started_at. | Relèves propres / autorisées |
| mobility | POST | `/api/v1/shifts/end/` | 200 | shift_id,ended_at. | Relèves propres / autorisées |
| mobility | GET | `/api/v1/shifts/` | 200 | query page,page_size. | Relèves propres / autorisées |
| notifications | GET | `/api/v1/notifications/` | 200 | query unread,page,page_size. | Notifications du destinataire uniquement |
| notifications | GET | `/api/v1/notifications/unread-count/` | 200 | aucun corps. | Notifications du destinataire uniquement |
| notifications | POST | `/api/v1/notifications/{id}/read/` | 200 | aucun corps. | Notifications du destinataire uniquement |
| notifications | POST | `/api/v1/notifications/read-all/` | 200 | aucun corps. | Notifications du destinataire uniquement |

## 3. DRIVER — Chauffeur — portail Angular

| Module | Méthode | Endpoint | HTTP succès | Entrée | Périmètre |
|---|---|---|---:|---|---|
| accounts | GET | `/api/v1/auth/me/` | 200 | aucun corps. | Compte courant |
| registry | GET | `/api/v1/drivers/` | 200 | query page,page_size. | Profil propre |
| registry | POST | `/api/v1/drivers/` | 201 | profil du compte courant. | Profil propre |
| registry | GET | `/api/v1/drivers/{id}/` | 200 | aucun corps. | Profil propre |
| registry | PATCH | `/api/v1/drivers/{id}/` | 200 | champs métier modifiables seulement ; statut exclu. | Profil propre |
| registry | GET | `/api/v1/vehicles/` | 200 | query page,page_size. | Véhicules associés ; lecture (à confirmer) |
| registry | GET | `/api/v1/vehicles/{id}/` | 200 | aucun corps. | Véhicules associés ; lecture (à confirmer) |
| registry | GET | `/api/v1/documents/` | 200 | query page,page_size. | Documents de son profil chauffeur |
| registry | POST | `/api/v1/documents/` | 201 | vehicle_id ou driver_id,type,expires_on,file multipart. | Documents de son profil chauffeur |
| registry | GET | `/api/v1/documents/{id}/` | 200 | aucun corps. | Documents de son profil chauffeur |
| registry | PATCH | `/api/v1/documents/{id}/` | 200 | champs métier modifiables seulement ; statut exclu. | Documents de son profil chauffeur |
| registry | GET | `/api/v1/assignments/` | 200 | query page,page_size. | Associations propres ; lecture |
| registry | POST | `/api/v1/assignments/` | 201 | vehicle_id,driver_id,starts_at,ends_at optionnel. | Écriture chauffeur à confirmer ; ne pas activer par défaut |
| registry | GET | `/api/v1/assignments/{id}/` | 200 | aucun corps. | Associations propres ; lecture |
| registry | PATCH | `/api/v1/assignments/{id}/` | 200 | champs métier modifiables seulement ; statut exclu. | Écriture chauffeur à confirmer ; ne pas activer par défaut |
| control | GET | `/api/v1/drivers/{id}/qr/` | 200 | aucun corps. | QR personnel |
| mobility | POST | `/api/v1/shifts/start/` | 201 | assignment_id,started_at. | Relèves propres / autorisées |
| mobility | POST | `/api/v1/shifts/end/` | 200 | shift_id,ended_at. | Relèves propres / autorisées |
| mobility | GET | `/api/v1/shifts/` | 200 | query page,page_size. | Relèves propres / autorisées |
| notifications | GET | `/api/v1/notifications/` | 200 | query unread,page,page_size. | Notifications du destinataire uniquement |
| notifications | GET | `/api/v1/notifications/unread-count/` | 200 | aucun corps. | Notifications du destinataire uniquement |
| notifications | POST | `/api/v1/notifications/{id}/read/` | 200 | aucun corps. | Notifications du destinataire uniquement |
| notifications | POST | `/api/v1/notifications/read-all/` | 200 | aucun corps. | Notifications du destinataire uniquement |

## 4. MUNICIPAL_AGENT — Agent municipal — portail Angular

| Module | Méthode | Endpoint | HTTP succès | Entrée | Périmètre |
|---|---|---|---:|---|---|
| accounts | GET | `/api/v1/auth/me/` | 200 | aucun corps. | Compte courant |
| registry | GET | `/api/v1/owners/` | 200 | query page,page_size. | Périmètre municipal ; création/modification assistée à confirmer selon opération |
| registry | POST | `/api/v1/owners/` | 201 | profil du compte courant. | Périmètre municipal ; création/modification assistée à confirmer selon opération |
| registry | GET | `/api/v1/owners/{id}/` | 200 | aucun corps. | Périmètre municipal ; création/modification assistée à confirmer selon opération |
| registry | PATCH | `/api/v1/owners/{id}/` | 200 | champs métier modifiables seulement ; statut exclu. | Périmètre municipal ; création/modification assistée à confirmer selon opération |
| registry | POST | `/api/v1/owners/{id}/validate/` | 200 | decision APPROVE ou REJECT, reason si refus ; statut REJECTED en cas de refus. | Validation auditée |
| registry | GET | `/api/v1/drivers/` | 200 | query page,page_size. | Périmètre municipal ; création/modification assistée à confirmer selon opération |
| registry | POST | `/api/v1/drivers/` | 201 | profil du compte courant. | Périmètre municipal ; création/modification assistée à confirmer selon opération |
| registry | GET | `/api/v1/drivers/{id}/` | 200 | aucun corps. | Périmètre municipal ; création/modification assistée à confirmer selon opération |
| registry | PATCH | `/api/v1/drivers/{id}/` | 200 | champs métier modifiables seulement ; statut exclu. | Périmètre municipal ; création/modification assistée à confirmer selon opération |
| registry | POST | `/api/v1/drivers/{id}/validate/` | 200 | decision APPROVE ou REJECT, reason si refus ; statut REJECTED en cas de refus. | Validation auditée |
| registry | GET | `/api/v1/vehicles/` | 200 | query page,page_size. | Périmètre municipal ; création/modification assistée à confirmer selon opération |
| registry | POST | `/api/v1/vehicles/` | 201 | type,registration_number,zone déclarée optionnelle. | Périmètre municipal ; création/modification assistée à confirmer selon opération |
| registry | GET | `/api/v1/vehicles/{id}/` | 200 | aucun corps. | Périmètre municipal ; création/modification assistée à confirmer selon opération |
| registry | PATCH | `/api/v1/vehicles/{id}/` | 200 | champs métier modifiables seulement ; statut exclu. | Périmètre municipal ; création/modification assistée à confirmer selon opération |
| registry | POST | `/api/v1/vehicles/{id}/validate/` | 200 | decision APPROVE ou REJECT, reason si refus ; statut REJECTED en cas de refus. | Validation auditée |
| registry | GET | `/api/v1/documents/` | 200 | query page,page_size. | Périmètre municipal ; création/modification assistée à confirmer selon opération |
| registry | POST | `/api/v1/documents/` | 201 | vehicle_id ou driver_id,type,expires_on,file multipart. | Périmètre municipal ; création/modification assistée à confirmer selon opération |
| registry | GET | `/api/v1/documents/{id}/` | 200 | aucun corps. | Périmètre municipal ; création/modification assistée à confirmer selon opération |
| registry | PATCH | `/api/v1/documents/{id}/` | 200 | champs métier modifiables seulement ; statut exclu. | Périmètre municipal ; création/modification assistée à confirmer selon opération |
| registry | POST | `/api/v1/documents/{id}/validate/` | 200 | decision APPROVE ou REJECT, reason si refus ; statut REJECTED en cas de refus. | Validation auditée |
| registry | GET | `/api/v1/assignments/` | 200 | query page,page_size. | Périmètre municipal ; création/modification assistée à confirmer selon opération |
| registry | POST | `/api/v1/assignments/` | 201 | vehicle_id,driver_id,starts_at,ends_at optionnel. | Périmètre municipal ; création/modification assistée à confirmer selon opération |
| registry | GET | `/api/v1/assignments/{id}/` | 200 | aucun corps. | Périmètre municipal ; création/modification assistée à confirmer selon opération |
| registry | PATCH | `/api/v1/assignments/{id}/` | 200 | champs métier modifiables seulement ; statut exclu. | Périmètre municipal ; création/modification assistée à confirmer selon opération |
| control | POST | `/api/v1/vehicles/{id}/qr/` | 201 | aucun ; 409 si non validé. | Émission/révocation auditée |
| control | GET | `/api/v1/vehicles/{id}/qr/` | 200 | aucun corps. | QR du registre municipal |
| control | POST | `/api/v1/drivers/{id}/qr/` | 201 | aucun corps. | Émission/révocation auditée |
| control | GET | `/api/v1/drivers/{id}/qr/` | 200 | aucun corps. | QR du registre municipal |
| control | POST | `/api/v1/qr/{id}/revoke/` | 200 | reason. | Émission/révocation auditée |
| control | POST | `/api/v1/qr/verify/` | 200 | vehicle_token,driver_token. | Vérification autorisée |
| control | GET | `/api/v1/inspections/` | 200 | query page,page_size. | Lecture municipale |
| control | GET | `/api/v1/inspections/{id}/` | 200 | aucun corps. | Lecture municipale |
| mobility | GET | `/api/v1/shifts/` | 200 | query page,page_size. | Lecture municipale |
| mobility | POST | `/api/v1/traffic-counts/` | 201 | started_at,duration_minutes,tuk_count,cyclo_count,location. | Comptages autorisés |
| mobility | GET | `/api/v1/traffic-counts/` | 200 | query page,page_size. | Comptages autorisés |
| analytics | GET | `/api/v1/analytics/overview/` | 200 | query from,to,zone. | Analyse autorisée ; données minimisées |
| analytics | GET | `/api/v1/analytics/heatmap/` | 200 | query from,to,source inspections ou traffic_counts. | Analyse autorisée ; données minimisées |
| analytics | GET | `/api/v1/analytics/anomalies/` | 200 | query from,to,page. | Analyse autorisée ; données minimisées |
| analytics | GET | `/api/v1/analytics/traffic/` | 200 | query from,to,zone. | Analyse autorisée ; données minimisées |
| analytics | POST | `/api/v1/analytics/simulation/` | 200 | proposed_quota entier positif ou nul. | Analyse autorisée ; données minimisées |
| notifications | GET | `/api/v1/notifications/` | 200 | query unread,page,page_size. | Notifications du destinataire uniquement |
| notifications | GET | `/api/v1/notifications/unread-count/` | 200 | aucun corps. | Notifications du destinataire uniquement |
| notifications | POST | `/api/v1/notifications/{id}/read/` | 200 | aucun corps. | Notifications du destinataire uniquement |
| notifications | POST | `/api/v1/notifications/read-all/` | 200 | aucun corps. | Notifications du destinataire uniquement |
| ai_agents | POST | `/api/v1/ai/chat/` | 200 | question. | Analyse autorisée ; données minimisées |
| ai_agents | POST | `/api/v1/ai/verify/` | 200 | document_id. | Analyse autorisée ; données minimisées |
| ai_agents | POST | `/api/v1/ai/fraud/` | 200 | reference_id. | Analyse autorisée ; données minimisées |
| ai_agents | POST | `/api/v1/ai/mobility/` | 200 | from,to,zone optionnelle. | Analyse autorisée ; données minimisées |
| ai_agents | POST | `/api/v1/ai/advice/` | 200 | proposed_quota. | Analyse autorisée ; données minimisées |
| ai_agents | POST | `/api/v1/ai/report/` | 202 | question,from,to. | Analyse autorisée ; données minimisées |
| ai_agents | GET | `/api/v1/ai/history/` | 200 | query page,page_size. | Historique de ses analyses uniquement |
| ai_agents | GET | `/api/v1/ai/history/{id}/` | 200 | aucun corps. | Historique de ses analyses uniquement |

## 5. POLICE — Police — application React Native

| Module | Méthode | Endpoint | HTTP succès | Entrée | Périmètre |
|---|---|---|---:|---|---|
| accounts | GET | `/api/v1/auth/me/` | 200 | aucun corps. | Compte courant |
| control | POST | `/api/v1/qr/verify/` | 200 | vehicle_token,driver_token. | Vérification autorisée |
| control | POST | `/api/v1/inspections/` | 201 | client_id,vehicle_token,driver_token,inspected_at,location. | Ses contrôles |
| control | GET | `/api/v1/inspections/` | 200 | query page,page_size. | Ses contrôles |
| control | GET | `/api/v1/inspections/{id}/` | 200 | aucun corps. | Ses contrôles |
| control | GET | `/api/v1/sync/pull/` | 200 | snapshot complet MVP. | Synchronisation police |
| control | POST | `/api/v1/sync/push/` | 200 | items: liste des entrées inspection ; statuts ACCEPTED/DUPLICATE/CONFLICT/REJECTED. | Synchronisation police |
| mobility | POST | `/api/v1/traffic-counts/` | 201 | started_at,duration_minutes,tuk_count,cyclo_count,location. | Comptages autorisés |
| mobility | GET | `/api/v1/traffic-counts/` | 200 | query page,page_size. | Comptages autorisés |
| notifications | GET | `/api/v1/notifications/` | 200 | query unread,page,page_size. | Notifications du destinataire uniquement |
| notifications | GET | `/api/v1/notifications/unread-count/` | 200 | aucun corps. | Notifications du destinataire uniquement |
| notifications | POST | `/api/v1/notifications/{id}/read/` | 200 | aucun corps. | Notifications du destinataire uniquement |
| notifications | POST | `/api/v1/notifications/read-all/` | 200 | aucun corps. | Notifications du destinataire uniquement |

## 6. DECISION_MAKER — Décideur municipal — dashboard Angular

| Module | Méthode | Endpoint | HTTP succès | Entrée | Périmètre |
|---|---|---|---:|---|---|
| accounts | GET | `/api/v1/auth/me/` | 200 | aucun corps. | Compte courant |
| mobility | GET | `/api/v1/traffic-counts/` | 200 | query page,page_size. | Comptages autorisés |
| analytics | GET | `/api/v1/analytics/overview/` | 200 | query from,to,zone. | Analyse autorisée ; données minimisées |
| analytics | GET | `/api/v1/analytics/heatmap/` | 200 | query from,to,source inspections ou traffic_counts. | Analyse autorisée ; données minimisées |
| analytics | GET | `/api/v1/analytics/anomalies/` | 200 | query from,to,page. | Analyse autorisée ; données minimisées |
| analytics | GET | `/api/v1/analytics/traffic/` | 200 | query from,to,zone. | Analyse autorisée ; données minimisées |
| analytics | POST | `/api/v1/analytics/simulation/` | 200 | proposed_quota entier positif ou nul. | Analyse autorisée ; données minimisées |
| notifications | GET | `/api/v1/notifications/` | 200 | query unread,page,page_size. | Notifications du destinataire uniquement |
| notifications | GET | `/api/v1/notifications/unread-count/` | 200 | aucun corps. | Notifications du destinataire uniquement |
| notifications | POST | `/api/v1/notifications/{id}/read/` | 200 | aucun corps. | Notifications du destinataire uniquement |
| notifications | POST | `/api/v1/notifications/read-all/` | 200 | aucun corps. | Notifications du destinataire uniquement |
| ai_agents | POST | `/api/v1/ai/chat/` | 200 | question. | Analyse autorisée ; données minimisées |
| ai_agents | POST | `/api/v1/ai/verify/` | 200 | document_id. | Analyse autorisée ; données minimisées |
| ai_agents | POST | `/api/v1/ai/fraud/` | 200 | reference_id. | Analyse autorisée ; données minimisées |
| ai_agents | POST | `/api/v1/ai/mobility/` | 200 | from,to,zone optionnelle. | Analyse autorisée ; données minimisées |
| ai_agents | POST | `/api/v1/ai/advice/` | 200 | proposed_quota. | Analyse autorisée ; données minimisées |
| ai_agents | POST | `/api/v1/ai/report/` | 202 | question,from,to. | Analyse autorisée ; données minimisées |
| ai_agents | GET | `/api/v1/ai/history/` | 200 | query page,page_size. | Historique de ses analyses uniquement |
| ai_agents | GET | `/api/v1/ai/history/{id}/` | 200 | aucun corps. | Historique de ses analyses uniquement |

## 7. ADMIN — Administrateur — portail interne

| Module | Méthode | Endpoint | HTTP succès | Entrée | Périmètre |
|---|---|---|---:|---|---|
| accounts | GET | `/api/v1/auth/me/` | 200 | aucun corps. | Compte courant |
| registry | GET | `/api/v1/owners/` | 200 | query page,page_size. | Accès registre à confirmer ; non explicitement accordé hors validation |
| registry | POST | `/api/v1/owners/` | 201 | profil du compte courant. | Accès registre à confirmer ; non explicitement accordé hors validation |
| registry | GET | `/api/v1/owners/{id}/` | 200 | aucun corps. | Accès registre à confirmer ; non explicitement accordé hors validation |
| registry | PATCH | `/api/v1/owners/{id}/` | 200 | champs métier modifiables seulement ; statut exclu. | Accès registre à confirmer ; non explicitement accordé hors validation |
| registry | POST | `/api/v1/owners/{id}/validate/` | 200 | decision APPROVE ou REJECT, reason si refus ; statut REJECTED en cas de refus. | Validation auditée |
| registry | GET | `/api/v1/drivers/` | 200 | query page,page_size. | Accès registre à confirmer ; non explicitement accordé hors validation |
| registry | POST | `/api/v1/drivers/` | 201 | profil du compte courant. | Accès registre à confirmer ; non explicitement accordé hors validation |
| registry | GET | `/api/v1/drivers/{id}/` | 200 | aucun corps. | Accès registre à confirmer ; non explicitement accordé hors validation |
| registry | PATCH | `/api/v1/drivers/{id}/` | 200 | champs métier modifiables seulement ; statut exclu. | Accès registre à confirmer ; non explicitement accordé hors validation |
| registry | POST | `/api/v1/drivers/{id}/validate/` | 200 | decision APPROVE ou REJECT, reason si refus ; statut REJECTED en cas de refus. | Validation auditée |
| registry | GET | `/api/v1/vehicles/` | 200 | query page,page_size. | Accès registre à confirmer ; non explicitement accordé hors validation |
| registry | POST | `/api/v1/vehicles/` | 201 | type,registration_number,zone déclarée optionnelle. | Accès registre à confirmer ; non explicitement accordé hors validation |
| registry | GET | `/api/v1/vehicles/{id}/` | 200 | aucun corps. | Accès registre à confirmer ; non explicitement accordé hors validation |
| registry | PATCH | `/api/v1/vehicles/{id}/` | 200 | champs métier modifiables seulement ; statut exclu. | Accès registre à confirmer ; non explicitement accordé hors validation |
| registry | POST | `/api/v1/vehicles/{id}/validate/` | 200 | decision APPROVE ou REJECT, reason si refus ; statut REJECTED en cas de refus. | Validation auditée |
| registry | GET | `/api/v1/documents/` | 200 | query page,page_size. | Accès registre à confirmer ; non explicitement accordé hors validation |
| registry | POST | `/api/v1/documents/` | 201 | vehicle_id ou driver_id,type,expires_on,file multipart. | Accès registre à confirmer ; non explicitement accordé hors validation |
| registry | GET | `/api/v1/documents/{id}/` | 200 | aucun corps. | Accès registre à confirmer ; non explicitement accordé hors validation |
| registry | PATCH | `/api/v1/documents/{id}/` | 200 | champs métier modifiables seulement ; statut exclu. | Accès registre à confirmer ; non explicitement accordé hors validation |
| registry | POST | `/api/v1/documents/{id}/validate/` | 200 | decision APPROVE ou REJECT, reason si refus ; statut REJECTED en cas de refus. | Validation auditée |
| registry | GET | `/api/v1/assignments/` | 200 | query page,page_size. | Accès registre à confirmer ; non explicitement accordé hors validation |
| registry | POST | `/api/v1/assignments/` | 201 | vehicle_id,driver_id,starts_at,ends_at optionnel. | Accès registre à confirmer ; non explicitement accordé hors validation |
| registry | GET | `/api/v1/assignments/{id}/` | 200 | aucun corps. | Accès registre à confirmer ; non explicitement accordé hors validation |
| registry | PATCH | `/api/v1/assignments/{id}/` | 200 | champs métier modifiables seulement ; statut exclu. | Accès registre à confirmer ; non explicitement accordé hors validation |
| control | POST | `/api/v1/vehicles/{id}/qr/` | 201 | aucun ; 409 si non validé. | Émission/révocation auditée |
| control | POST | `/api/v1/drivers/{id}/qr/` | 201 | aucun corps. | Émission/révocation auditée |
| control | POST | `/api/v1/qr/{id}/revoke/` | 200 | reason. | Émission/révocation auditée |
| analytics | GET | `/api/v1/analytics/overview/` | 200 | query from,to,zone. | Analyse autorisée ; données minimisées |
| analytics | GET | `/api/v1/analytics/heatmap/` | 200 | query from,to,source inspections ou traffic_counts. | Analyse autorisée ; données minimisées |
| analytics | GET | `/api/v1/analytics/anomalies/` | 200 | query from,to,page. | Analyse autorisée ; données minimisées |
| analytics | GET | `/api/v1/analytics/traffic/` | 200 | query from,to,zone. | Analyse autorisée ; données minimisées |
| analytics | POST | `/api/v1/analytics/simulation/` | 200 | proposed_quota entier positif ou nul. | Analyse autorisée ; données minimisées |
| notifications | GET | `/api/v1/notifications/` | 200 | query unread,page,page_size. | Notifications du destinataire uniquement |
| notifications | GET | `/api/v1/notifications/unread-count/` | 200 | aucun corps. | Notifications du destinataire uniquement |
| notifications | POST | `/api/v1/notifications/{id}/read/` | 200 | aucun corps. | Notifications du destinataire uniquement |
| notifications | POST | `/api/v1/notifications/read-all/` | 200 | aucun corps. | Notifications du destinataire uniquement |
| ai_agents | POST | `/api/v1/ai/chat/` | 200 | question. | Analyse autorisée ; données minimisées |
| ai_agents | POST | `/api/v1/ai/verify/` | 200 | document_id. | Analyse autorisée ; données minimisées |
| ai_agents | POST | `/api/v1/ai/fraud/` | 200 | reference_id. | Analyse autorisée ; données minimisées |
| ai_agents | POST | `/api/v1/ai/mobility/` | 200 | from,to,zone optionnelle. | Analyse autorisée ; données minimisées |
| ai_agents | POST | `/api/v1/ai/advice/` | 200 | proposed_quota. | Analyse autorisée ; données minimisées |
| ai_agents | POST | `/api/v1/ai/report/` | 202 | question,from,to. | Analyse autorisée ; données minimisées |
| ai_agents | GET | `/api/v1/ai/history/` | 200 | query page,page_size. | Historique de ses analyses uniquement |
| ai_agents | GET | `/api/v1/ai/history/{id}/` | 200 | aucun corps. | Historique de ses analyses uniquement |

## 8. Extensions approuvées et en cours — hors contrat v2.1 initial

Les routes `issued-documents` ci-dessous sont approuvées pour l’extension du
contrat et l’implémentation. Leur mode courant est strictement démonstratif :
les PDFs indiquent « SPÉCIMEN — NON OFFICIEL » et ne peuvent pas être valides
juridiquement. Les règles municipales et modèles officiels restent à fournir ;
leur absence bloque toute émission officielle. Les routes `/reports/` demeurent
des propositions non approuvées.

| Méthode | Endpoint (préfixe `/api/v1`) | Rôles proposés | Usage |
|---|---|---|---|
| POST | `/issued-documents/issue/` | MUNICIPAL_AGENT habilité | Approuver et déclencher génération PDF |
| GET | `/issued-documents/` | OWNER, DRIVER, MUNICIPAL_AGENT | Liste propre ou municipale |
| GET | `/issued-documents/{id}/` | OWNER, DRIVER, MUNICIPAL_AGENT | Détail autorisé |
| GET | `/issued-documents/{id}/download/` | OWNER, DRIVER, MUNICIPAL_AGENT | PDF privé |
| GET | `/issued-documents/verify/{token}/` | POLICE, MUNICIPAL_AGENT | Vérification minimale |
| POST | `/issued-documents/{id}/revoke/` | MUNICIPAL_AGENT habilité | Révocation motivée |
| POST | `/reports/` | POLICE | Signaler une non-conformité |
| GET | `/reports/` | POLICE, MUNICIPAL_AGENT | Ses signalements ou périmètre municipal |
| GET | `/reports/{id}/` | POLICE, MUNICIPAL_AGENT | Détail autorisé |
| POST | `/reports/{id}/assign/` | MUNICIPAL_AGENT | Attribution |
| POST | `/reports/{id}/resolve/` | MUNICIPAL_AGENT | Résolution |
| POST | `/reports/{id}/dismiss/` | MUNICIPAL_AGENT | Classement motivé |
| GET | `/reports/statistics/` | MUNICIPAL_AGENT, DECISION_MAKER | Statistiques agrégées |

Le détail des payloads et réponses des documents délivrés figure dans
`09_CONTRATS_API.md`. La permission de délivrance est réservée à
`MUNICIPAL_AGENT` ; `ADMIN` n’a aucun pouvoir implicite. Les signalements hors
ligne nécessitent toujours une extension distincte du contrat de synchronisation.

## 9. Intégration et validation

- En-tête `Authorization: Bearer <access_token>` sur les routes protégées. Listes paginées : `count`, `next`, `previous`, `results`. Uploads multipart privés.
- Erreurs : 400 validation, 401 authentification, 403 rôle, 404 objet absent/hors périmètre, 409 conflit, 429 limite, 503 dépendance indisponible.
- `zone` : type et valeurs exactes non précisés par le contrat ; vérifier le serializer réel.
- Ne pas confondre visibilité des boutons Angular/React Native et contrôle des permissions Django. Tester les accès inter-comptes, les rôles interdits, les champs de statut et les écritures privilégiées.
- Les propriétaires/chauffeurs ne disposent pas de route de lecture directe des inspections dans le contrat actuel ; prévoir une extension filtrée si nécessaire.
- Les exemples JSON complets des réponses se trouvent dans `09_CONTRATS_API.md`. Comparer ce catalogue au schéma OpenAPI réel et aux tests DRF avant intégration.

## 10. Inventaire de contrôle exhaustif du contrat

Les accès ci-dessous reproduisent les indications du contrat, indépendamment des propositions de restriction par rôle ci-dessus.

| Module | Méthode | Endpoint | HTTP | Accès contractuel |
|---|---|---|---:|---|
| core | GET | `/api/v1/health/` | 200 | public ; 503 si DB indisponible. |
| core | GET | `/api/v1/schema/` | 200 | équipe ; exemple abrégé, JSON OpenAPI complet généré. |
| accounts | POST | `/api/v1/auth/register/` | 201 | public. |
| accounts | POST | `/api/v1/auth/login/` | 200 | public. |
| accounts | POST | `/api/v1/auth/refresh/` | 200 | refresh valide. |
| accounts | GET | `/api/v1/auth/me/` | 200 | authentifié. |
| registry | GET | `/api/v1/owners/` | 200 | propriétaire/chauffeur concerné ou mairie selon opération ; police lecture minimale via control. |
| registry | POST | `/api/v1/owners/` | 201 | propriétaire/chauffeur concerné ou mairie selon opération ; police lecture minimale via control. |
| registry | GET | `/api/v1/owners/{id}/` | 200 | propriétaire/chauffeur concerné ou mairie selon opération ; police lecture minimale via control. |
| registry | PATCH | `/api/v1/owners/{id}/` | 200 | propriétaire/chauffeur concerné ou mairie selon opération ; police lecture minimale via control. |
| registry | POST | `/api/v1/owners/{id}/validate/` | 200 | agent municipal/admin. |
| registry | GET | `/api/v1/drivers/` | 200 | propriétaire/chauffeur concerné ou mairie selon opération ; police lecture minimale via control. |
| registry | POST | `/api/v1/drivers/` | 201 | propriétaire/chauffeur concerné ou mairie selon opération ; police lecture minimale via control. |
| registry | GET | `/api/v1/drivers/{id}/` | 200 | propriétaire/chauffeur concerné ou mairie selon opération ; police lecture minimale via control. |
| registry | PATCH | `/api/v1/drivers/{id}/` | 200 | propriétaire/chauffeur concerné ou mairie selon opération ; police lecture minimale via control. |
| registry | POST | `/api/v1/drivers/{id}/validate/` | 200 | agent municipal/admin. |
| registry | GET | `/api/v1/vehicles/` | 200 | propriétaire/chauffeur concerné ou mairie selon opération ; police lecture minimale via control. |
| registry | POST | `/api/v1/vehicles/` | 201 | propriétaire/chauffeur concerné ou mairie selon opération ; police lecture minimale via control. |
| registry | GET | `/api/v1/vehicles/{id}/` | 200 | propriétaire/chauffeur concerné ou mairie selon opération ; police lecture minimale via control. |
| registry | PATCH | `/api/v1/vehicles/{id}/` | 200 | propriétaire/chauffeur concerné ou mairie selon opération ; police lecture minimale via control. |
| registry | POST | `/api/v1/vehicles/{id}/validate/` | 200 | agent municipal/admin. |
| registry | GET | `/api/v1/documents/` | 200 | propriétaire/chauffeur concerné ou mairie selon opération ; police lecture minimale via control. |
| registry | POST | `/api/v1/documents/` | 201 | propriétaire/chauffeur concerné ou mairie selon opération ; police lecture minimale via control. |
| registry | GET | `/api/v1/documents/{id}/` | 200 | propriétaire/chauffeur concerné ou mairie selon opération ; police lecture minimale via control. |
| registry | PATCH | `/api/v1/documents/{id}/` | 200 | propriétaire/chauffeur concerné ou mairie selon opération ; police lecture minimale via control. |
| registry | POST | `/api/v1/documents/{id}/validate/` | 200 | agent municipal/admin. |
| registry | GET | `/api/v1/assignments/` | 200 | propriétaire/chauffeur concerné ou mairie selon opération ; police lecture minimale via control. |
| registry | POST | `/api/v1/assignments/` | 201 | propriétaire/chauffeur concerné ou mairie selon opération ; police lecture minimale via control. |
| registry | GET | `/api/v1/assignments/{id}/` | 200 | propriétaire/chauffeur concerné ou mairie selon opération ; police lecture minimale via control. |
| registry | PATCH | `/api/v1/assignments/{id}/` | 200 | propriétaire/chauffeur concerné ou mairie selon opération ; police lecture minimale via control. |
| control | POST | `/api/v1/vehicles/{id}/qr/` | 201 | mairie/admin. |
| control | GET | `/api/v1/vehicles/{id}/qr/` | 200 | propriétaire concerné/mairie. |
| control | POST | `/api/v1/drivers/{id}/qr/` | 201 | mairie/admin. |
| control | GET | `/api/v1/drivers/{id}/qr/` | 200 | chauffeur concerné/mairie. |
| control | POST | `/api/v1/qr/{id}/revoke/` | 200 | mairie/admin. |
| control | POST | `/api/v1/qr/verify/` | 200 | police/mairie. |
| control | POST | `/api/v1/inspections/` | 201 | police. |
| control | GET | `/api/v1/inspections/` | 200 | police ses contrôles/mairie. |
| control | GET | `/api/v1/inspections/{id}/` | 200 | police concernée/mairie. |
| control | GET | `/api/v1/sync/pull/` | 200 | police. |
| control | POST | `/api/v1/sync/push/` | 200 | police. |
| mobility | POST | `/api/v1/shifts/start/` | 201 | chauffeur concerné/propriétaire autorisé. |
| mobility | POST | `/api/v1/shifts/end/` | 200 | chauffeur concerné/propriétaire autorisé. |
| mobility | GET | `/api/v1/shifts/` | 200 | concerné/mairie. |
| mobility | POST | `/api/v1/traffic-counts/` | 201 | police/agent municipal. |
| mobility | GET | `/api/v1/traffic-counts/` | 200 | police/mairie/décideur. |
| analytics | GET | `/api/v1/analytics/overview/` | 200 | mairie/décideur/admin. |
| analytics | GET | `/api/v1/analytics/heatmap/` | 200 | mairie/décideur/admin. |
| analytics | GET | `/api/v1/analytics/anomalies/` | 200 | mairie/décideur/admin. |
| analytics | GET | `/api/v1/analytics/traffic/` | 200 | mairie/décideur/admin. |
| analytics | POST | `/api/v1/analytics/simulation/` | 200 | mairie/décideur/admin. |
| notifications | GET | `/api/v1/notifications/` | 200 | destinataire. |
| notifications | GET | `/api/v1/notifications/unread-count/` | 200 | destinataire. |
| notifications | POST | `/api/v1/notifications/{id}/read/` | 200 | destinataire. |
| notifications | POST | `/api/v1/notifications/read-all/` | 200 | destinataire. |
| ai_agents | POST | `/api/v1/ai/chat/` | 200 | mairie/décideur/admin. |
| ai_agents | POST | `/api/v1/ai/verify/` | 200 | mairie/décideur/admin. |
| ai_agents | POST | `/api/v1/ai/fraud/` | 200 | mairie/décideur/admin. |
| ai_agents | POST | `/api/v1/ai/mobility/` | 200 | mairie/décideur/admin. |
| ai_agents | POST | `/api/v1/ai/advice/` | 200 | mairie/décideur/admin. |
| ai_agents | POST | `/api/v1/ai/report/` | 202 | mairie/décideur/admin. |
| ai_agents | GET | `/api/v1/ai/history/` | 200 | auteur autorisé. |
| ai_agents | GET | `/api/v1/ai/history/{id}/` | 200 | auteur autorisé. |
