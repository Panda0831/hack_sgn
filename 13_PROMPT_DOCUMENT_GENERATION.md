# Prompt 13 — Délivrance et génération automatique des documents

## Mission Codex
Tu es ingénieur Django senior. Implémente cette extension de A à Z dans le dépôt Mobi’501 existant, sur `feature/document-generation` depuis `develop`. Ne recrée aucun des huit modules. Lis AGENTS.md si présent, 00_INSTRUCTIONS_COMMUNES.md, BACKEND_DEVELOPMENT_PLAN.md, 03_PROMPT_REGISTRY.md, 04_PROMPT_CONTROL.md, 07_PROMPT_NOTIFICATIONS.md, 09_CONTRATS_API.md et la section 8 de Mobi501_API_PAR_ROLE.md. Inspecte le code réel, les migrations, permissions, services, événements, Docker et tests. Vérifie git status et préserve les changements locaux. Présente les écarts et le plan, puis implémente les éléments non bloqués. Ne te limite pas à proposer du code.

## Objectif métier
- Certificat de capacité pour un chauffeur ; autorisation d'exploitation pour un véhicule, accessible à son propriétaire habilité.
- Après décision explicite de délivrance par un agent municipal habilité, générer automatiquement le PDF, sans ressaisie. Ne pas confondre validation du profil ou d'un justificatif avec décision de délivrance. Réutiliser le workflow existant s'il représente déjà cette décision.
- Templates officiels encore inconnus : créer deux templates HTML/CSS A4 provisoires portant clairement « SPÉCIMEN — NON OFFICIEL ». Pas de signature, cachet, durée légale ou logo officiel inventés. Prévoir configuration/version de template et règles de délivrance validées par la commune avant usage réel. Mode démonstration explicite ; refuser l'émission officielle si configuration réglementaire absente.
- Aucun LLM nécessaire à la délivrance ; Gemini ne décide jamais de la validité juridique.

## Architecture et données
Étendre registry, accounts, notifications, core et control via interfaces publiques ; analytics et ai_agents seulement via selectors agrégés si utile. Pas de neuvième app ni dépendance circulaire. Utiliser Django/DRF, PostgreSQL/PostGIS, JWT, Celery/Redis existants. WeasyPrint dans Docker avec dépendances système et polices disponibles ; versions compatibles verrouillées. Templates locaux de confiance uniquement, échappement HTML, interdire ressources réseau et accès fichiers arbitraires. Stockage privé via Django Storage ; aucun lien MEDIA_URL public.

Créer IssuedDocument distinct des justificatifs Document : UUID, reference_number unique, document_type CAPACITY_CERTIFICATE/OPERATING_AUTHORIZATION, driver OU vehicle (contrainte DB selon type), bénéficiaire à l'émission, approved_by, approved_at, issued_at, expires_at nullable seulement si règle autorisée, status PENDING_GENERATION/ISSUED/GENERATION_FAILED/REVOKED, pdf_file, template_version, snapshot minimal immuable des données approuvées, checksum SHA256, identifiant de vérification opaque unique, revoked_at/by/reason, created_at/updated_at. Expiration calculée à la lecture (ne jamais présenter un document expiré comme valide). Index sur cible/type/statut/échéance. Adapter noms aux conventions existantes. Historiser les renouvellements ; ne pas écraser les anciens PDF. Définir une règle anti-doublon par cible/type pour les délivrances en cours et valides, y compris concurrence, avec verrou transactionnel et contraintes adaptées. Prévoir renouvellement explicite après expiration/révocation ; ne pas inventer une politique de renouvellement anticipé.

## Services et workflow
1. Vérifier permissions, cible active, justificatifs requis approuvés et règles configurées. Réutiliser registry sans exiger comme justificatif le document que l'on cherche à délivrer. Toute règle inconnue est un blocage pour usage officiel, pas une approbation implicite.
2. Dans transaction.atomic, verrouiller cible, enregistrer décision, référence et snapshot ; idempotence par clé de requête et acteur (même payload = même document ; payload différent = 409). Audit de la décision. Déclencher tâche après commit ; réconciliation des tâches en attente si broker indisponible.
3. Worker idempotent : générer PDF depuis snapshot, inclure référence, type, dates, informations nécessaires, QR distinct des QR chauffeur/véhicule. Réutiliser signature Ed25519/kid existante si adaptée, avec type de jeton distinct et identifiant opaque sans données personnelles. Vérifier la signature et l'état en DB ; ne jamais considérer signature seule comme preuve de validité actuelle. Aucun jeton complet dans logs. Gérer retries bornés, échec visible et reprise autorisée ; nettoyer fichiers orphelins. Ne jamais ressusciter un document révoqué lors d'une course avec le worker.
4. Marquer ISSUED seulement après stockage réussi ; notifier le bénéficiaire une seule fois après commit. Révocation motivée, auditée, idempotente ; notifier le bénéficiaire. Vérification retourne état actuel et minimum d'informations. Hors ligne : statut non confirmé si cache absent/périmé ; ne pas prétendre vérifier une révocation en temps réel.
5. Intégrer à get_compliance_status sans casser la gestion des justificatifs historiques ; documenter la transition et les règles de coexistence. Ne pas invalider rétroactivement tous les dossiers existants.

## Contrat API proposé (à faire approuver avant modification du contrat partagé)
Préfixe /api/v1 ; objets directs, listes paginées count/next/previous/results, erreurs normalisées existantes. Rôles réels OWNER, DRIVER, MUNICIPAL_AGENT, POLICE, DECISION_MAKER, ADMIN. ADMIN n'a pas automatiquement le pouvoir de délivrer.

| Méthode | Route | Succès | Accès |
|---|---|---|---|
| POST | /issued-documents/issue/ | 202 (200 replay) | MUNICIPAL_AGENT habilité |
| GET | /issued-documents/ | 200 | OWNER/DRIVER propres, MUNICIPAL_AGENT périmètre |
| GET | /issued-documents/{id}/ | 200 | mêmes droits objet |
| GET | /issued-documents/{id}/download/ | 200 application/pdf | mêmes droits objet |
| GET | /issued-documents/verify/{token}/ | 200 | POLICE/MUNICIPAL_AGENT habilités |
| POST | /issued-documents/{id}/revoke/ | 200 | MUNICIPAL_AGENT habilité |

POST issue : Idempotency-Key obligatoire, corps exemple `{"document_type":"CAPACITY_CERTIFICATE","driver_id":"<uuid>"}` ; pour autorisation, vehicle_id seul. Dates et acteur calculés côté serveur selon règles approuvées. Réponse exemple (UUID illustratif) : `{"id":"<uuid>","reference_number":"DEMO-0001","document_type":"CAPACITY_CERTIFICATE","driver_id":"<uuid>","vehicle_id":null,"status":"PENDING_GENERATION","issued_at":null,"expires_at":null,"template_version":"demo-v1","download_available":false}`. GET détail/liste mêmes champs utiles ; filtres type/status/cible autorisés. Download PDF en pièce jointe, 409 si non prêt ; accès historique selon politique explicite. Verify réponse minimale `{"reference_number":"DEMO-0001","document_type":"CAPACITY_CERTIFICATE","valid":false,"status":"REVOKED","expires_at":null,"is_demo":true}` ; jeton inconnu/altéré erreur générique, aucun fichier ni PII. Revoke corps `{"reason":"Motif administratif"}` ; réponse détail actualisé. Documenter 400/401/403/404/409/429/503 selon cas ; objet tiers 404. Ne pas exposer tokens dans listes, logs, URL de téléchargement. Masquer chemin de vérification dans logs d'accès et désactiver cache/referrer appropriés.

## Notifications et intégration
Événements issued_document.ready/revoked/generation_failed ; destinataire vérifié, clé de déduplication, pas de données sensibles dans message. Échec au service municipal habilité ; rappels d'expiration réutilisant J-30/J-7/J-1/J0 sans doublons. Dashboard : délivrés par type/période, expirés/révoqués, échecs ; Gemini facultatif via agrégats autorisés, aucune PII externe. Coordonner fichiers partagés avec intégrateur ; ne pas modifier mobility.

## Tests obligatoires
- Chauffeur et véhicule éligibles ; mauvais type/cible, dossier incomplet, profil non actif, règle officielle absente, date limite et fuseau.
- OWNER/DRIVER/POLICE/DECISION_MAKER sans droit d'émission ; agent non habilité ; accès croisé aux détails et PDF ; pas de fichier public ; payload ne peut usurper acteur/statut.
- Rejeu identique, conflit de clé, concurrence réelle PostgreSQL, rollback, panne broker, retry worker, révocation concurrente, notification unique.
- PDF réel dans Docker : signature %PDF, texte/référence et mention spécimen, QR décodable, stockage privé ; test template malveillant/ressource externe, jeton altéré/révoqué/expiré ; absence de régression QR existant.
- Migrations base neuve et upgrade, tests intégration DRF et Celery, schéma OpenAPI, fixtures fictives reproductibles.

## Validation et livrables
Exécuter les commandes de 00_INSTRUCTIONS_COMMUNES.md : Django check, makemigrations --check --dry-run, migrate (base de test/upgrade sûre), pytest ciblé puis global, ruff check ., spectacular --file /tmp/schema.yaml --validate. Tester réellement avec PostgreSQL/PostGIS et worker Docker. Ne pas effacer de données ni modifier migrations fusionnées. Documenter commandes et résultats exacts, tests non exécutés et blocages.
Produire docs/validation/document_generation.md et docs/api/issued_documents.md : toutes les routes, payloads, réponses HTTP réelles anonymisées (PDF décrit par headers et vérification binaire), erreurs, permissions, procédure démo et configuration templates. Mettre à jour contrat/catalogue après accord intégrateur. Fournir diff, migrations, instructions Docker et proposition de commit `feat(registry): issue administrative documents`. Pas de push/merge sans accord. Done seulement si tests verts, aucun endpoint cassé, génération et téléchargement démontrés, limites réglementaires explicites.
