# TODO priorisé — prochaines étapes Mobi'501

Ce plan est une feuille de route séparée de [TODO_MOBI501.md](TODO_MOBI501.md).
Il réordonne les tâches encore ouvertes selon leur valeur opérationnelle et leurs
dépendances. Les tâches déjà réalisées ne sont pas recopiées. Les éléments marqués
partiels dans le suivi général sont détaillés ici en travaux restants.

Légende : `[x]` terminé, `[~]` partiel avec le reste précisé, `[ ]` à faire.

## P0 — Rendre le contrôle policier fiable hors ligne

Objectif : permettre un contrôle terrain même sans réseau et synchroniser les
résultats sans perte ni doublon.

- [x] Ajouter SQLite pour stocker le snapshot minimal du registre et la file locale.
- [x] Alimenter le cache avec `sync/pull/` et les clés publiques avant les contrôles.
- [~] Vérifier hors ligne la signature, la révocation, le statut et la conformité du snapshot ; les dates détaillées des pièces ne sont pas dans le cache.
- [~] Persister contrôles, notes et GPS dans SQLite ; la note de contrôle n'est pas encore transmise par `sync/push/`.
- [x] Reprendre `sync/push/` à la reconnexion avec idempotence, reprise et état visible.
- [x] Faire du double scan QR + GPS le parcours normal de l'agent.
- [ ] Recetter un contrôle hors ligne de bout en bout, y compris réseau interrompu pendant l'envoi.

## P1 — Émettre et vérifier les titres officiels F14

Objectif : produire des titres municipaux vérifiables, traçables et révocables.

- [x] Créer les modèles de certificats officiels et de modèles de certificats.
- [x] Ajouter la numérotation séquentielle annuelle `CC-AAAA-NNNNNN` / `AE-AAAA-NNNNNN`.
- [x] Générer le PDF de manière asynchrone après validation municipale.
- [x] Stocker le PDF en privé et enregistrer son empreinte SHA-256.
- [x] Ajouter un QR de vérification qui ne révèle aucune donnée personnelle.
- [x] Exposer téléchargement, vérification, révocation et renouvellement avec contrôle des rôles.
- [x] Notifier l'émission, l'échec de génération et les échéances J-30/J-7/J-1/J.
- [x] Couvrir numérotation concurrente, accès privé, révocation et renouvellement dans les tests.

## P2 — Traiter les signalements F15

Objectif : permettre le signalement et le traitement municipal sans sanction
automatique.

- [x] Créer le modèle `authority_reports` et les motifs officiels.
- [x] Créer un signalement policier lié à un contrôle ou à une fiche, pour véhicule,
  chauffeur, propriétaire, document ou association.
- [x] Enregistrer description et position, avec au plus trois preuves dans un stockage privé.
- [x] Accepter les signalements de façon idempotente dans `sync/push/`; formulaire mobile, file SQLite et reprise des preuves intégrés.
- [x] Ajouter la prise en charge et la décision municipale confirmer/classer.
- [x] Créer des notifications internes à la mairie, au policier et au titulaire après décision humaine; les notifications push restent à faire.
- [x] Garder toute décision humaine : aucune suspension ni sanction automatique.
- [~] L'API couvre doublons, pièces privées, permissions et synchronisation; la recette mobile hors ligne reste à faire.

## P3 — Donner aux rôles municipaux et aux usagers leurs écrans web

Objectif : compléter les parcours de l’administration web pour le traitement
quotidien.

- [x] Réserver le web à l’administration; les propriétaires et chauffeurs n’ont pas d’espace web.
- [x] Ajouter le registre web et la validation municipale des dossiers.
- [x] Ajouter la gestion des documents et des titres officiels F14.
- [x] Ajouter la file des signalements, les décisions municipales F15 et la consultation authentifiée des preuves privées.
- [x] Ajouter le centre de notifications web.
- [x] Ajouter l'assistant IA web avec sources et limites visibles.
- [x] Ajouter l'export CSV à l'observatoire analytics.
- [x] Vérifier les rôles et permissions des routes et actions web.

## P4 — Compléter mobilité et notifications

Objectif : rendre les comptages corrigeables et les notifications configurables sur
les appareils.

- [ ] Permettre la correction d'un comptage et conserver son historique.
- [ ] Mettre les comptages 5/10/15 minutes dans la file hors ligne avec GPS et reprise.
- [ ] Ajouter les préférences de notifications.
- [ ] Enregistrer de manière optionnelle les appareils et jetons push Expo.
- [ ] Ajouter les alertes locales de synchronisation et leur état de lecture.
- [ ] Tester opt-in, révocation d'un appareil et permissions de notification.

## P5 — Fermer les écarts API restants

- [x] Ajouter la récupération de mot de passe via API.
- [ ] Exposer l'historique complet des associations et relèves au mobile et au web.
- [x] Inclure la réception des signalements dans `sync/push/` avec idempotence.
- [x] Vérifier schéma OpenAPI, permissions et documentation pour les nouveaux endpoints intégrés.

## P6 — Recette intégrée et suivi

- [ ] Créer un véhicule avec deux chauffeurs associés et valider leurs dossiers.
- [ ] Générer puis vérifier les titres, y compris un QR valide, expiré et révoqué.
- [ ] Exécuter un contrôle policier hors ligne avec résultat, GPS et observation.
- [ ] Créer un signalement hors ligne avec une preuve, puis synchroniser sans doublon.
- [ ] Vérifier les notifications ciblées web/mobile et les permissions entre rôles.
- [ ] Faire un comptage, l'afficher sur la carte et tester sa correction.
- [ ] Vérifier une réponse IA avec sources, limites et panne du fournisseur.
- [ ] À chaque merge, exécuter les vérifications backend, mobile, web et Docker listées
  dans `TODO_MOBI501.md`, puis mettre à jour les deux suivis.
