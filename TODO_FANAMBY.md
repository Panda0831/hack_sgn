# TODO — Fanamby

Périmètre principal : application mobile policier, contrôles terrain et
synchronisation hors ligne. Les priorités référencent
[TODO_PRIORISE.md](TODO_PRIORISE.md).

## P0 — Contrôle policier hors ligne

- [ ] Ajouter SQLite pour le snapshot du registre et la file locale.
- [ ] Récupérer `sync/pull/` et mettre en cache les clés publiques, révocations,
  véhicules, chauffeurs et associations.
- [ ] Vérifier localement signature QR, révocation, statut et échéances.
- [ ] Persister contrôle, observation et GPS avant tout envoi réseau.
- [ ] Reprendre les envois à la reconnexion via `sync/push/`, sans doublons.
- [ ] Afficher clairement l'état local, en attente, accepté ou en erreur.
- [ ] Faire du double scan QR + GPS le parcours principal ; garder la démo séparée.
- [ ] Après livraison de l'API F15 par Ryan, ajouter formulaire et file hors ligne
  des signalements avec preuves.
- [ ] Recetter contrôle et signalement sans réseau, puis synchronisation après reconnexion.

## P4 — Comptages et notifications mobiles

- [ ] Permettre de corriger un comptage et conserver les valeurs envoyées.
- [ ] Mettre les comptages 5/10/15 minutes, leur GPS et leur synchronisation dans la file hors ligne.
- [ ] Ajouter les alertes locales pour les erreurs et reprises de synchronisation.
- [ ] Ajouter l'enregistrement push Expo de manière optionnelle, après le contrat de Ryan.
- [ ] Gérer le refus de permission et la désactivation des notifications.

## Vérification mobile

- [ ] Vérifier les permissions caméra, localisation, stockage et notifications.
- [ ] Couvrir QR valide/expiré/révoqué, GPS absent, doublon et erreur serveur.
- [ ] Exécuter `npm exec tsc -- --noEmit` dans `mobile/` après les changements.
- [ ] Documenter la procédure de recette mobile dans `mobile/README.md`.
