# TODO priorisé — prochaines étapes Mobi'501

Ce plan est une feuille de route séparée de [TODO_MOBI501.md](TODO_MOBI501.md).
Il réordonne les tâches encore ouvertes selon leur valeur opérationnelle et leurs
dépendances. Les tâches déjà réalisées ne sont pas recopiées. Les éléments marqués
partiels dans le suivi général sont détaillés ici en travaux restants.

## P0 — Rendre le contrôle policier fiable hors ligne

Objectif : permettre un contrôle terrain même sans réseau et synchroniser les
résultats sans perte ni doublon.

- [ ] Ajouter SQLite pour stocker le snapshot minimal du registre et la file locale.
- [ ] Alimenter le cache avec `sync/pull/` et les clés publiques avant les contrôles.
- [ ] Vérifier localement la signature QR, la révocation, le statut et les échéances.
- [ ] Persister contrôles, observations et GPS en attente d'envoi.
- [ ] Reprendre `sync/push/` à la reconnexion avec idempotence, reprise et état visible.
- [ ] Faire du double scan QR + GPS le parcours normal et reléguer les exemples de démonstration.
- [ ] Recetter un contrôle hors ligne de bout en bout, y compris réseau interrompu pendant l'envoi.

## P1 — Émettre et vérifier les titres officiels F14

Objectif : produire des titres municipaux vérifiables, traçables et révocables.

- [ ] Créer les modèles de certificats officiels et de modèles de certificats.
- [ ] Ajouter la numérotation séquentielle annuelle `CC-AAAA-NNNNNN` / `AE-AAAA-NNNNNN`.
- [ ] Générer le PDF de manière asynchrone après validation municipale.
- [ ] Stocker le PDF en privé et enregistrer son empreinte SHA-256.
- [ ] Ajouter un QR de vérification qui ne révèle aucune donnée personnelle.
- [ ] Exposer téléchargement, vérification, révocation et renouvellement avec contrôle des rôles.
- [ ] Notifier l'émission, l'échec de génération et les échéances J-30/J-7/J-1/J.
- [ ] Vérifier numérotation concurrente, accès privé, révocation et renouvellement par tests.

## P2 — Traiter les signalements F15

Objectif : permettre le signalement et le traitement municipal sans sanction
automatique.

- [ ] Créer le modèle `authority_reports` et les motifs officiels.
- [ ] Créer un signalement policier lié à un contrôle ou à une fiche, pour véhicule,
  chauffeur, propriétaire, document ou association.
- [ ] Enregistrer description et position, avec au plus trois preuves dans un stockage privé.
- [ ] Synchroniser les signalements hors ligne avec idempotence et reprise contrôlée.
- [ ] Ajouter la prise en charge et la décision municipale confirmer/classer.
- [ ] Notifier le policier et le titulaire au moment approprié.
- [ ] Garder toute décision humaine : aucune suspension ni sanction automatique.
- [ ] Recetter doublons, pièces privées, permissions et synchronisation hors ligne.

## P3 — Donner aux rôles municipaux et aux usagers leurs écrans web

Objectif : compléter le dashboard admin par les parcours nécessaires au traitement
quotidien.

- [ ] Ajouter l'espace propriétaire et l'espace chauffeur avec leurs permissions.
- [ ] Ajouter le registre web et la validation municipale des dossiers.
- [ ] Ajouter la gestion des documents et des titres officiels F14.
- [ ] Ajouter la file des signalements et les décisions municipales F15.
- [ ] Ajouter le centre de notifications web.
- [ ] Ajouter l'assistant IA web avec sources et limites visibles.
- [ ] Ajouter l'export CSV à l'observatoire analytics.
- [ ] Vérifier que chaque écran et action respecte les rôles et permissions.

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

- [ ] Ajouter la récupération de mot de passe via API.
- [ ] Exposer l'historique complet des associations et relèves au mobile et au web.
- [ ] Inclure les signalements dans le flux de synchronisation hors ligne commun.
- [ ] Vérifier schéma OpenAPI, permissions et documentation pour chaque nouvel endpoint.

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
