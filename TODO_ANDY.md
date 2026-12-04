# TODO — Andy

Périmètre principal : dashboard web, parcours municipaux et recette intégrée.
Les priorités référencent [TODO_PRIORISE.md](TODO_PRIORISE.md).

Périmètre confirmé : Angular est réservé aux comptes ADMIN. Les propriétaires et
chauffeurs n’ont pas d’espace web ; leurs dossiers et documents sont gérés par
l’administration. L’application mobile reste l’interface des policiers pour le
contrôle QR et la création/synchronisation des signalements. Les écrans ci-dessous
sont des vues Angular, sans rendu de templates Django.

## P3 — Parcours web par rôle

- [x] Respecter le périmètre ADMIN : pas d’espaces propriétaire/chauffeur dans le web ; l’admin gère leurs dossiers.
- [~] Registre Angular : dossiers propriétaires/chauffeurs/véhicules, validation, documents privés et affectations ; l’API ne fournit pas encore l’historique d’audit complet des associations.
- [x] Intégrer F14 : consultation, émission asynchrone, téléchargement privé, révocation et renouvellement des titres officiels ; modèles approuvés requis côté backend.
- [~] Intégrer F15 : file, prise en charge et décision humaine ; l’interface montre le nombre de preuves, mais leur consultation privée n’est pas exposée par l’API.
- [x] Ajouter le centre de notifications web.
- [x] Ajouter l’assistant IA avec sources, limites et états d’absence visibles.
- [x] Ajouter l’export CSV des indicateurs et points chargés dans l’observatoire Analytics.
- [x] Vérifier la route ADMIN seule ; tests de garde couvrant MUNICIPAL_AGENT, DECISION_MAKER, OWNER, DRIVER et POLICE.

## Coordination avec l'équipe

- [x] Vérifier les contrats API F14/F15 déjà livrés et aligner les états d’interface Angular.
- [ ] Aligner avec Fanamby les états de synchronisation et les informations visibles côté web.
- [x] Garder à jour les parcours et la documentation dans `web/README.md` et `docs/validation/`.

## Recette intégrée

- [~] Vérifier émission, génération PDF, téléchargement privé et révocation F14 par ADMIN ; reste à recetter avec un modèle officiel approuvé en environnement intégré.
- [ ] Vérifier création mobile, synchronisation, traitement web et décision d'un signalement F15.
- [ ] Vérifier notifications ciblées et permissions entre rôles.
- [~] Vérifier les sources/limites affichées et le repli Analytics en panne IA ; reste à recetter la panne du chat dans l’interface Assistance.
- [x] Exécuter `npm test -- --watch=false` et `npm run build` dans `web/` après les changements.
- [ ] Coordonner la recette bout-en-bout avec Ryan et Fanamby et reporter les résultats
      dans `TODO_MOBI501.md`.
