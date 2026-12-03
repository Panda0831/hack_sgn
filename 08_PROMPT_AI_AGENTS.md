# Prompt — module ai_agents

Copie ce prompt avec `00_INSTRUCTIONS_COMMUNES.md` et `09_CONTRATS_API.md` dans ton assistant de code.

## Mission
Implémente de A à Z le module `ai_agents` dans `backend/apps/ai_agents/`, branche `feature/ai_agents`. Dépendances : registry, analytics ; notifications via événements. Respecte toutes les instructions communes et le plan v2.

## Périmètre obligatoire
Google Gemini API SDK google-genai, GEMINI_API_KEY/GEMINI_MODEL côté serveur. MobiVerify, MobiFraud, MobiPulse, MobiAdvisor, MobiAssistant ; orchestrateur avec outils allowlistés typés, droits utilisateur propagés, sources et limites, validation structurée des sorties, max appels/temps/tokens, retries bornés. Outils lecture uniquement et simulation déterministe ; aucune mutation, sanction, SQL libre, donnée personnelle inutile. Rapports asynchrones Celery, historique privé, états QUEUED/RUNNING/SUCCEEDED/FAILED. Prioriser Assistant/Verify/Pulse. Panne Gemini ne bloque pas métier.

## API à implémenter
Implémente toutes les opérations de la section `ai_agents` du contrat API, avec les statuts et réponses exacts. Ne crée pas de routes implicites supplémentaires via ModelViewSet ; limiter les méthodes explicitement. Documenter paramètres, entrées, sorties et erreurs.

## Tests spécifiques
Mock SDK, outil inconnu/interdit, injection dans données, arguments invalides, panne/timeout/quota, réponse malformée, absence de données, accès historique tiers, rapport asynchrone.

## Livraison
Applique les six étapes communes. Fournis un rapport de validation spécifique, liste des migrations, interfaces publiques, résultats de tests, exemples HTTP et procédure de démo. Si une dépendance manque, indique le blocage et utilise des mocks uniquement dans les tests.
# Instructions communes obligatoires

Tu es ingénieur backend senior Django. Travaille dans le dépôt existant, pas dans un projet parallèle. Lis BACKEND_DEVELOPMENT_PLAN.md, le présent contrat API et les instructions communes avant toute modification. Inspecte git status, les applications, migrations, dépendances et tests existants. Ne supprime ni ne réécris le travail des autres. Signale les écarts de contrat avant de coder.

## Conventions
- Django/DRF, PostgreSQL/PostGIS, UUID, UTC ISO 8601, JSON snake_case, GeoJSON longitude puis latitude, JWT Bearer. Angular et React Native sont clients. Gemini via google-genai uniquement côté serveur.
- Views minces, serializers pour validation, services transactionnels pour écritures, selectors pour lectures. Utiliser select_related/prefetch_related, contraintes DB, index utiles, pagination stable. Pas de couche abstraite inutile.
- Permissions explicites par rôle ET objet, filtrage des querysets, aucune élévation de privilèges par payload. Secrets en variables d'environnement, pas de données personnelles dans les logs ou fixtures. Limiter taille des entrées, uploads et appels externes. Pas de SQL libre.
- Respecter le contrat API fourni : réponses objet direct, listes paginées, erreurs normalisées. Toute modification de contrat exige accord de l'intégrateur et mise à jour OpenAPI + exemples + tests.
- Une branche courte par module depuis develop. Ne modifier config, dépendances ou contrats partagés qu'avec l'intégrateur. Ne pas réécrire les migrations fusionnées. Utiliser les interfaces publiques des autres modules ; mocks uniquement dans tests. Ne pas créer de faux modèles concurrents. Si une migration amont manque, développer les fonctions isolées puis attendre son intégration avant la migration dépendante.

## Processus obligatoire A à Z
1. Inventorier l'existant, dépendances et risques ; présenter un plan court et vérifier la branche. Créer la branche si nécessaire sans écraser les changements locaux.
2. Implémenter modèles et contraintes, migrations, serializers, services/selectors, permissions, vues/routes, documentation OpenAPI et admin si utile. Écrire les tests en parallèle. Ne pas laisser de TODO bloquant ni de réponse factice en production.
3. Ajouter fixtures fictives reproductibles et tests positifs, négatifs, permissions, limites, concurrence/idempotence lorsque pertinent. Mock des services externes ; tester avec PostgreSQL/PostGIS, pas SQLite.
4. Exécuter réellement : `docker compose exec backend python manage.py check`, `docker compose exec backend python manage.py makemigrations --check --dry-run`, `docker compose exec backend python manage.py migrate`, `docker compose exec backend pytest`, `docker compose exec backend ruff check .`. Générer/valider OpenAPI avec `python manage.py spectacular --file /tmp/schema.yaml --validate` dans le conteneur. Tester migrations sur base de test neuve et mise à niveau sans effacer la base de travail. Adapter commandes si dépôt différent et le signaler.
5. Vérifier les réponses HTTP réelles avec tests DRF (statut, corps, schéma, droits). Mettre à jour les exemples contractuels uniquement si approuvés. Produire `docs/validation/<module>.md` avec commandes, résultats réels, endpoints, fichiers, limites, tests non exécutés. Ne jamais prétendre qu'un test passe sans l'avoir lancé.
6. Revoir diff, secrets, migrations et régressions. Proposer commit conventionnel et PR vers develop ; ne pas pousser/fusionner sans autorisation. Definition of Done : contrat respecté, tests verts, migration valide, permissions vérifiées, CI verte, démo reproductible. Si bloqué, livrer état exact et actions restantes.
