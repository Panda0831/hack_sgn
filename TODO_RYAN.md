# TODO — Ryan

Périmètre principal : backend, contrats API et règles métier. Les priorités
référencent [TODO_PRIORISE.md](TODO_PRIORISE.md).

## P1 — Titres officiels F14

- [ ] Définir modèles et migrations pour certificats et modèles de certificats.
- [ ] Garantir une numérotation annuelle séquentielle et sûre en concurrence.
- [ ] Ajouter la génération PDF asynchrone après validation municipale.
- [ ] Stocker les fichiers en privé et calculer leur empreinte SHA-256.
- [ ] Ajouter QR de vérification sans donnée personnelle.
- [ ] Ajouter endpoints et permissions pour télécharger, vérifier, révoquer et renouveler.
- [ ] Déclencher les notifications d'émission, d'échec et d'échéance.
- [ ] Documenter le contrat API pour Andy (écrans web) et Fanamby (mobile).
- [ ] Couvrir permissions, numérotation, génération et révocation par tests ciblés.

## P2 — API des signalements F15

- [ ] Créer `authority_reports`, ses statuts et ses motifs officiels.
- [ ] Permettre la création par un policier avec cible, description et position.
- [ ] Autoriser au plus trois preuves, conservées dans un stockage privé.
- [ ] Ajouter prise en charge et décision municipale confirmer/classer.
- [ ] Exposer les objets et actions nécessaires à Andy pour la file web.
- [ ] Garder les décisions manuelles : aucun blocage ni sanction automatique.
- [ ] Ajouter tests de rôles, preuves privées, transitions, doublons et décisions.

## P5 — Écarts API transverses

- [ ] Ajouter la récupération de mot de passe via API.
- [ ] Exposer l'historique complet des associations et relèves.
- [ ] Ajouter les signalements au flux `sync/push/` avec idempotence et conflits explicites.
- [ ] Publier les contrats mis à jour dans OpenAPI et `docs/validation/`.

## Intégration

- [ ] Prévenir Andy et Fanamby dès que les contrats F14/F15 sont stabilisés.
- [ ] Appliquer les migrations et vérifier le schéma OpenAPI après chaque lot.
- [ ] Partager les endpoints, exemples de requêtes et réponses d'erreur avec l'équipe.
