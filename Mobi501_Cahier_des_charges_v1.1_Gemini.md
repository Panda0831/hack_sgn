# Mobi’501 — Cahier des charges fonctionnel et technique

SMART MOBILITY 501 / HACKATHON 48 H

Plateforme intelligente de recensement, de contrôle et de régulation des tuk-tuk et cyclo-pousse à Toamasina.  

| Cadre | Choix retenus |
| --- | --- |
| Bénéficiaire | Commune urbaine de Toamasina |
| Web / mobile | Angular / React Native |
| Serveur / données | Django REST Framework / PostgreSQL + PostGIS |
| Intelligence artificielle | Agents IA via Google Gemini API, sans entraînement local |
| Version | 1.1 — proposition de prototype, décembre 2026 |

### Proposition de valeur

Un véhicule, plusieurs chauffeurs, une identité vérifiable. Chaque contrôle et chaque comptage contribue à une meilleure connaissance de la mobilité. Les notifications facilitent la régularisation et les agents IA assistent les décideurs.  

### Plan du document

1. Objectifs et acteurs • 2. Parcours métier • 3. Contrôle et innovations • 4. Notifications • 5. Agents IA • 6. Architecture et données • 7. API et sécurité • 8. Planning et recette • 9. Déploiement et limites.  

## 01 / Objectifs et acteurs

Le hackathon demande une solution fonctionnelle d’aide à la décision pour la commune : connaître le parc, identifier les acteurs, vérifier la conformité, contrôler malgré un réseau faible, fiabiliser les données, comprendre la répartition et éclairer la régulation et l’anticipation.  

### Objectifs

Centraliser les dossiers, identifier les véhicules et chauffeurs, gérer leurs associations multiples, faciliter les contrôles hors ligne, produire des données géographiques et fournir des alertes et recommandations fondées sur des données vérifiables.  

| Acteur | Interface et responsabilités |
| --- | --- |
| Propriétaire | Web : inscrire ses véhicules, associer des chauffeurs, consulter les documents, QR et notifications. |
| Chauffeur | Web : dossier personnel, certificat, associations et relèves facultatives. |
| Agent municipal | Web : inscription assistée, vérification, validation, corrections et suivi des anomalies. |
| Agent de contrôle habilité | Mobile : double scan, contrôle, comptage, synchronisation et alertes opérationnelles. |
| Décideur municipal | Web : statistiques, carte, rapports, simulations et assistant IA. |
| Administrateur | Web : comptes, rôles, paramètres, audit et sécurité. |

### Périmètre

Pas de réservation de trajets, de paiement, de suivi GPS permanent ni de sanction automatique. Les conducteurs sans smartphone peuvent utiliser une carte physique et une inscription assistée.  

## 02 / Parcours métier et règles

| Module | Exigences fonctionnelles |
| --- | --- |
| F01 — Comptes | Inscription propriétaire/chauffeur, connexion, récupération du mot de passe, comptes agents créés par administration. Un compte peut cumuler les rôles autorisés. |
| F02 — Véhicules | Type, propriétaire, photo, couleur, immatriculation ou identifiant physique si applicable, zone déclarée, autorisation et échéance. |
| F03 — Chauffeurs | Identité, photo, contact, justificatifs et certificat de capacité selon les règles applicables. |
| F04 — Associations | Relation plusieurs-à-plusieurs : dates, statut, historique, ajout/retrait par propriétaire, information du chauffeur. |
| F05 — Validation | Dossier en attente, à corriger, validé, rejeté ou suspendu ; motif et journal de décision. |
| F06 — QR Codes | Après validation, QR véhicule imprimable et carte chauffeur avec photo et QR distinct. Signature vérifiable, identifiant opaque, révocation et réédition. |

### Règles essentielles

Un propriétaire peut posséder plusieurs véhicules. Un véhicule a un propriétaire courant dans le modèle proposé. Un chauffeur peut être associé à plusieurs véhicules et inversement. Un changement de chauffeur ne modifie pas le QR du véhicule. Un document expiré ne peut être déclaré valide. Les décisions administratives restent humaines.  

### Exemple

Le tuk-tuk TMM-001 est conduit le matin par A et l’après-midi par B. Les deux chauffeurs disposent de leur propre carte ; le propriétaire conserve le même QR véhicule. Les horaires ne sont pas imposés.  

## 03 / Contrôle et innovations

### F07 — Contrôle mobile

L’agent authentifié scanne le QR du véhicule puis celui du chauffeur (ou recherche un identifiant). Il compare les photos, vérifie les documents, l’association et les statuts. Il enregistre date, lieu, résultat et observations. Résultats : conforme, non conforme selon les règles applicables, ou à vérifier. Une association manquante ne constitue pas automatiquement une infraction.  

### F08 — Mode hors ligne

Synchroniser au préalable les données minimales autorisées et les clés publiques. Vérifier localement les signatures et échéances. Afficher la dernière synchronisation ; si les données sont trop anciennes ou absentes, indiquer « à vérifier ». Stocker les contrôles avec UUID local et les transmettre à la reconnexion sans doublons.  

### F09 — Smart Relève 501

Prise et fin de service déclarées par chauffeur ou propriétaire ; historique et alerte en cas de chevauchement incohérent. Déclaration facultative : son absence ne vaut pas infraction.  

### F10 — Mobility Pulse 501

Collecter les coordonnées des contrôles autorisés et les agréger par zone avec PostGIS. Ajouter un comptage express de 5, 10 ou 15 minutes : deux compteurs, chronomètre, correction, GPS, durée réelle et enregistrement hors ligne. Débit horaire indicatif = nombre observé × 60 / durée en minutes.  

### F11 — Observatoire municipal

Indicateurs par type, quartier, période et statut ; carte des contrôles et carte distincte des comptages ; documents expirés, anomalies, évolution du registre et export CSV autorisé. Les contrôles ne mesurent pas à eux seuls la densité du trafic. Les comptages doivent être répétés pour comparer les flux.  

## 04 / Système de notifications

F12 — Centre de notifications commun au web Angular et au mobile React Native. Chaque événement métier produit une notification persistante, ciblée par rôle et par destinataire.  

| Déclencheur | Destinataire | Canal / moment |
| --- | --- | --- |
| Dossier soumis | Agent municipal | Interne, immédiat |
| Validation, rejet ou correction | Propriétaire / chauffeur concerné | Interne, immédiat |
| Document bientôt expiré | Titulaire concerné | Interne, J-30 / J-7 / J-1 |
| Document expiré | Titulaire et agent municipal habilité | Interne, jour J |
| Association ajoutée ou retirée | Chauffeur et propriétaire concernés | Interne, immédiat |
| Contrôle enregistré / irrégularité | Propriétaire, chauffeur concernés ; agent habilité si nécessaire | Interne, après synchronisation |
| Anomalie ou rapport IA disponible | Agent municipal / décideur habilité | Interne, après analyse |
| Synchronisation échouée | Agent de contrôle | Alerte locale mobile |

### Fonctionnalités utilisateur

Cloche avec compteur non lu, liste paginée, filtres par type et priorité, marquer une ou toutes comme lues, lien vers le dossier autorisé, préférences pour les canaux facultatifs. Aucun détail personnel sensible dans une notification push.  

### Canaux et priorités

MVP : notifications internes web/mobile et rappels planifiés. Push via Expo Notifications en option ; SMS ou e-mail en extension, avec consentement, fournisseur et budget validés. Les notifications ne remplacent pas une procédure officielle de notification administrative.  

## 05 / Architecture des notifications

### Traitement des événements

1. Django valide et enregistre l’action métier. 2. Un événement est enregistré dans la même transaction (outbox). 3. Un traitement crée les notifications destinataires après validation de la transaction. 4. Angular et React Native récupèrent les notifications via API. 5. Un service facultatif envoie les push ou SMS et journalise les tentatives.  

### Planification et fiabilité

Une commande Django planifiée (cron) vérifie quotidiennement les échéances. Pour le prototype, polling web/mobile toutes les 30 à 60 secondes lorsque l’application est active. En production, Celery et Redis peuvent gérer les tâches, reprises et envois asynchrones. Clé de déduplication par événement, destinataire et échéance ; nouvelles tentatives limitées avec temporisation.  

| Table | Champs essentiels |
| --- | --- |
| notifications | id, recipient_id, type, title, body, priority, entity_ref, created_at, read_at, dedup_key |
| notification_preferences | user_id, channel, event_type, enabled |
| notification_outbox | id, event_type, payload minimal, status, attempts, next_retry_at |
| device_tokens (option) | user_id, token, platform, active |
| notification_deliveries (option) | notification_id, channel, status, attempts, sent_at, error_code |

### API dédiée

GET /api/v1/notifications/ ; GET /api/v1/notifications/unread-count/ ; PATCH /api/v1/notifications/{id}/read/ ; POST /api/v1/notifications/read-all/ ; GET/PATCH /api/v1/notifications/preferences/ ; POST /api/v1/devices/ (option push).  

### Critères de recette

Un dossier validé déclenche une seule notification pour son titulaire. Un rappel J-7 n’est pas dupliqué par deux exécutions du planificateur. Un utilisateur ne peut ni lire ni modifier la notification d’un autre. Les alertes locales de synchronisation restent disponibles sans réseau.  

## 06 / Agents IA via API

F13 — Django orchestre les agents via Google Gemini API et le SDK Python google-genai. Gemini fournit les modèles ; aucun ML local, entraînement ni GPU nécessaire.  

| Agent | Mission et outils |
| --- | --- |
| MobiVerify (P1) | Analyser les dossiers et expliquer les incohérences détectées par les règles et recherches de similarité SQL. |
| MobiAssistant (P1) | Répondre aux questions municipales via les fonctions statistiques autorisées, avec période et sources. |
| MobiPulse (P1) | Interpréter les comptages et agrégats géographiques, signaler les données insuffisantes. |
| MobiFraud (P2) | Expliquer les alertes de doublons, chevauchements et contrôles spatialement incohérents. |
| MobiAdvisor (P2) | Comparer des scénarios de quotas calculés par Django et rédiger des recommandations. |

### Chaîne de traitement

Utilisateur → permissions Django → agent Gemini → outil autorisé → calcul ORM/PostGIS → résultat structuré → réponse avec sources et limites. Les agents n’ont ni accès SQL libre ni droit de modifier les dossiers.  

### Outils et garanties

get_vehicle_statistics, get_expired_documents, find_duplicate_records, get_inspection_anomalies, get_traffic_counts, get_district_statistics, simulate_quota. Les calculs et règles sont déterministes ; le LLM interprète les résultats. Sorties JSON validées, délais et coûts plafonnés, journalisation des appels, données minimisées et protection contre les instructions malveillantes contenues dans les documents. Une panne de l’API IA ne bloque ni les contrôles ni les notifications métier. Les recommandations sont soumises à vérification humaine. Aucune prévision fiable sans historique suffisant.  

## 07 / Architecture et modèle de données

| Couche | Technologies |
| --- | --- |
| Web | Angular, TypeScript, Angular Material, Leaflet, Chart.js |
| Mobile | React Native, Expo Camera, Expo Location, SQLite, SecureStore |
| Backend | Django, Django REST Framework, GeoDjango, Simple JWT |
| Données | PostgreSQL, PostGIS, index GiST, WGS84 (SRID 4326) |
| IA | Google Gemini API, google-genai, Tool Calling, orchestrateur Python |
| Infrastructure | Docker Compose, Git, Swagger / drf-spectacular, cron |

### Entités et relations

| Entité | Champs / relations principales |
| --- | --- |
| users, owners, drivers | Compte, rôles, profils, identité, contact ; inscription assistée possible. |
| vehicles, documents, qr_codes | Propriétaire courant, type, identifiants, photo ; documents datés ; QR signé et révocable. |
| vehicle_drivers, driver_shifts | Association N:N avec dates/statut ; relèves liées à une association. |
| inspections, traffic_counts | Agent, UUID, date, position, résultat ou compteurs et durée. |
| districts, anomalies | Polygones de quartiers ; alertes, preuves et état de vérification. |
| ai_analysis, ai_messages, ai_tool_calls | Analyse, sources, historique et consommation API. |
| audit_logs, notifications | Traçabilité et notifications (voir section 05). |

Les positions utilisent PointField ; les quartiers MultiPolygonField. Les distances sont calculées avec un type géographique ou une projection métrique adaptée. Les documents et photos sont stockés dans un espace privé, avec références en base.  

## 08 / API, interfaces et sécurité

| API /api/v1/ | Opérations principales |
| --- | --- |
| auth/register, login, refresh, me | Inscription et authentification |
| owners, drivers, vehicles | Consultation et gestion selon permissions |
| documents, documents/{id}/validate | Dépôt et validation administrative |
| assignments, shifts/start, shifts/end | Associations et relèves |
| qr/verify, vehicles/{id}/qr, drivers/{id}/qr | Vérification et récupération des identifiants |
| inspections, sync/pull, sync/push | Contrôles et synchronisation idempotente |
| traffic-counts, analytics/overview, analytics/heatmap | Comptages, statistiques et cartes |
| ai/chat, ai/verify, ai/mobility, ai/report | Agents IA et rapports |
| notifications/* | Centre de notifications (section 05) |

### Interfaces

Web : accueil, inscription, espaces propriétaire/chauffeur, validation municipale, registre, tableau de bord, carte, assistant IA et notifications. Mobile : connexion, scanner, résultat, contrôle, comptage, historique, synchronisation et notifications.  

### Exigences non fonctionnelles

HTTPS, permissions par rôle et par objet, mots de passe hachés, jetons sécurisés, limitation des requêtes, audit, sauvegardes et révocation des accès. Cache mobile minimal protégé et effaçable ; objectif de contrôle local inférieur à 2 secondes sur appareil cible, à tester. Interface responsive en français ; malgache à terme. GEMINI_API_KEY uniquement côté serveur, dans les variables d’environnement.  

## 09 / Planning, recette et déploiement

| Période | Travaux en parallèle |
| --- | --- |
| H0–H4 | Modèle de données, contrats API, règles officielles et maquettes. |
| H4–H20 | Django/PostGIS, Angular dossiers, React Native scanner et cache. |
| H20–H32 | Validation, double QR, synchronisation, notifications internes et comptage. |
| H32–H40 | Carte, agents IA prioritaires, rappels et intégration. |
| H40–H48 | Tests, corrections, jeu de démonstration, pitch et documentation. |

### Priorités et équipe

P1 : parcours complet inscription → validation → double scan hors ligne → synchronisation ; notifications internes et rappels ; comptage, carte et assistant IA. P2 : relèves, alertes de clonage, agents spécialisés supplémentaires et push. P3 : SMS, prévisions et simulation avancée. Répartition indicative pour cinq membres : backend, données/IA, web dossiers, mobile, dashboard/intégration.  

### Recette et livrables

Démontrer deux chauffeurs pour un véhicule, document expiré, QR révoqué, contrôle hors ligne puis synchronisation sans doublon, notification ciblée et rappel non dupliqué, comptage cartographié, réponse IA vérifiable et refus d’accès non autorisé. Livrer sources, migrations, Docker Compose, .env.example, Swagger, jeu anonymisé ou simulé, README et présentation.  

### Déploiement et limites

Pilote dans une zone à définir avec la mairie, formation des agents, impression des cartes et autocollants résistants à la pluie, suivi de la qualité des données puis extension progressive. Valider les habilitations, règles de conformité, conservation, quotas et coûts Gemini, canaux de notification. Les quotas restent du ressort des autorités.  

### Référence et statut

Fiche officielle Smart Mobility 501, Hackathon 48 h, 2 décembre 2026, pages 1–4. Les fonctionnalités, technologies complémentaires et priorités de ce cahier sont des propositions de conception ; les règles réglementaires et données réelles restent à confirmer.  
