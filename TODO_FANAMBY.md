# TODO — Fanamby

Périmètre principal : application mobile policier, contrôles terrain et
synchronisation hors ligne. Les priorités référencent
[TODO_PRIORISE.md](TODO_PRIORISE.md).

## P0 — Contrôle policier hors ligne

- [x] Ajouter SQLite pour le snapshot du registre et la file locale.
- [x] Récupérer `sync/pull/` au démarrage/retour réseau et mettre en cache les clés
  publiques, révocations, véhicules, chauffeurs et associations.
- [~] Vérifier localement signature QR, révocation et statut : conformité calculée
  par le serveur et âge du cache contrôlés ; les dates détaillées de pièces ne sont
  pas exposées par le snapshot.
- [~] Persister contrôle, observation et GPS avant tout envoi réseau : les trois
  restent dans SQLite ; l'API actuelle ne reçoit pas encore l'observation.
- [x] Reprendre les envois à la reconnexion via `sync/push/`, sans doublons.
- [x] Afficher l'état local, en attente, accepté ou en erreur dans la file et le détail.
- [~] Faire du double scan QR + GPS le parcours principal ; le scan réel est le seul
  parcours présenté, mais la position reste facultative à l'enregistrement local.
- [ ] Après livraison de l'API F15 par Ryan, ajouter formulaire et file hors ligne
  des signalements avec preuves.
- [ ] Recetter contrôle et signalement sans réseau, puis synchronisation après reconnexion.

## P4 — Comptages et notifications mobiles

- [ ] Permettre de corriger un comptage et conserver les valeurs envoyées.
- [ ] Mettre les comptages 5/10/15 minutes, leur GPS et leur synchronisation dans la file hors ligne.
- [x] Ajouter les alertes locales opt-in pour les contrôles conservés, refusés,
  en attente et synchronisés.
- [ ] Ajouter l'enregistrement push Expo de manière optionnelle, après le contrat de Ryan.
- [ ] Gérer le refus de permission et la désactivation des notifications.

## Vérification mobile

- [ ] Vérifier les permissions caméra, localisation, stockage et notifications.
- [ ] Couvrir QR valide/expiré/révoqué, GPS absent, doublon et erreur serveur.
- [x] Exécuter `npm exec tsc -- --noEmit` dans `mobile/` après les changements.
- [x] Documenter le cache hors ligne, sa limite de fraîcheur et les écarts API dans `mobile/README.md`.
