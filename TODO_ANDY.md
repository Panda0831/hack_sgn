# TODO — Andy

Périmètre principal : dashboard web, parcours municipaux et recette intégrée.
Les priorités référencent [TODO_PRIORISE.md](TODO_PRIORISE.md).

## P3 — Parcours web par rôle

- [ ] Ajouter des espaces propriétaire et chauffeur avec accès limité à leurs données.
- [ ] Ajouter registre web : dossiers, validation et historique des associations.
- [ ] Après livraison F14 par Ryan, ajouter gestion et consultation des titres officiels.
- [ ] Après livraison F15 par Ryan, ajouter file des signalements, prise en charge et décision.
- [ ] Ajouter le centre de notifications web.
- [ ] Ajouter l'assistant IA avec sources et limites visibles.
- [ ] Ajouter l'export CSV à l'observatoire analytics.
- [ ] Vérifier accès ADMIN, MUNICIPAL_AGENT, DECISION_MAKER, propriétaire et chauffeur.

## Coordination avec l'équipe

- [ ] Définir avec Ryan les contrats API et états d'interface avant de brancher F14/F15.
- [ ] Aligner avec Fanamby les états de synchronisation et les informations visibles côté web.
- [ ] Garder à jour les parcours et la documentation dans `web/README.md` et `docs/validation/`.

## Recette intégrée

- [ ] Vérifier dossier, validation municipale et cycle complet d'un titre F14.
- [ ] Vérifier création mobile, synchronisation, traitement web et décision d'un signalement F15.
- [ ] Vérifier notifications ciblées et permissions entre rôles.
- [ ] Vérifier une réponse IA avec sources, limites et panne du fournisseur.
- [ ] Exécuter `npm test -- --watch=false` et `npm run build` dans `web/` après les changements.
- [ ] Coordonner la recette bout-en-bout avec Ryan et Fanamby et reporter les résultats
  dans `TODO_MOBI501.md`.
