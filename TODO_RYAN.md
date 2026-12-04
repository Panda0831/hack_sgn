# TODO — Ryan

Périmètre principal : backend, contrats API et règles métier. Les priorités
référencent [TODO_PRIORISE.md](TODO_PRIORISE.md).

## P1 — Titres officiels F14

- [x] Définir modèles et migrations pour certificats, templates approuvés et séquences annuelles.
- [x] Garantir une numérotation annuelle séquentielle et sûre en concurrence (`CC-AAAA-NNNNNN` / `AE-AAAA-NNNNNN`).
- [x] Ajouter la génération PDF asynchrone après décision municipale explicite.
- [x] Stocker les fichiers en privé et calculer leur empreinte SHA-256.
- [x] Ajouter QR de vérification signé sans donnée personnelle.
- [x] Ajouter endpoints et permissions pour télécharger, vérifier, révoquer et renouveler.
- [x] Déclencher les notifications d'émission, d'échec et d'échéance J-30/J-7/J-1/J.
- [x] Documenter le contrat API pour Andy (écrans web) et Fanamby (mobile).
- [x] Couvrir permissions, concurrence, numérotation, génération, renouvellement et révocation par tests ciblés.

## P2 — API des signalements F15

- [x] Créer `authority_reports`, ses statuts et ses motifs officiels.
- [x] Permettre la création par un policier avec cible, description et position.
- [x] Autoriser au plus trois preuves, conservées dans un stockage privé.
- [x] Ajouter prise en charge et décision municipale confirmer/classer.
- [x] Exposer les objets et actions nécessaires à Andy pour la file web.
- [x] Garder les décisions manuelles : aucun blocage ni sanction automatique.
- [x] Ajouter tests de rôles, preuves privées, transitions, doublons et décisions (18 tests Control passent).

## P5 — Écarts API transverses

- [x] Ajouter la récupération de mot de passe via API (demande générique et confirmation avec UID/token).
- [x] Exposer l'historique complet des associations et relèves via filtres `status=active|ended|all`.
- [x] Ajouter les signalements au flux `sync/push/` avec idempotence et conflits explicites.
- [x] Publier les contrats mis à jour dans OpenAPI et `docs/validation/`.

## Intégration

- [ ] Prévenir Andy et Fanamby dès que les contrats F14/F15 sont stabilisés (validation des contrats effectuée, notification humaine restante).
- [x] Appliquer les migrations et vérifier le schéma OpenAPI après chaque lot.
- [x] Partager les endpoints, exemples de requêtes et réponses d'erreur avec l'équipe via OpenAPI et la documentation validation.
