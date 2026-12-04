# Rapport d’implémentation et de validation — Angular Mobi’501

## Périmètre réalisé

Modifications limitées à `web/`. Aucun changement backend ou React Native.

- Réorganisation de la navigation autour de la vue d’ensemble, du registre, de la conformité, de Mobilité & IA, des signalements et des utilisateurs (administrateurs uniquement). Les signalements disposent désormais de `/signalements`, séparé des onglets du registre.
- Barre supérieure avec accès direct aux signalements et notifications, compteur non lu alimenté par l’API, profil de session et déconnexion.
- Ajout de `/conformite` : dossiers actifs de chauffeurs/véhicules non conformes selon les champs backend, documents actifs expirés selon leur date d’échéance et états inconnus non présentés comme conformes.
- Mobilité & IA conserve les indicateurs existants et ajoute les routes `/mobilite-ia/carte`, `/pulse`, `/quotas` et `/ia`. L’ancienne URL `/analyses` redirige vers `/mobilite-ia`. Le schéma de carte statique non relié aux données a été retiré; les points disponibles sont montrés avec leurs coordonnées et limites.
- Le formulaire de dépôt filtre les types de justificatifs d’après la cible et le type de véhicule connu du registre. Le certificat de capacité et l’autorisation d’exploitation restent des documents uploadés.
- Retrait des parcours Angular qui émettaient, renouvelaient ou téléchargeaient les certificats/autorisations générés par l’ancien workflow. Les méthodes frontend d’émission manuelle des QR ont aussi été retirées; l’interface consulte les QR actifs créés par le backend.

## API réutilisées

Aucune nouvelle API n’a été inventée ni ajoutée. Les écrans réutilisent les services existants : `owners`, `drivers`, `vehicles`, `documents`, `assignments`, `authority-reports`, validations de dossiers/documents, consultation des QR et images QR, notifications non lues, agrégats/heatmap/simulation Analytics et agents IA de mobilité/conseil. L’assistant conversationnel reste accessible via `/assistance`.

## Limites backend visibles dans l’interface

- **Badge PDF chauffeur :** aucune API backend de badge n’a été trouvée dans l’audit. L’interface montre le QR chauffeur existant et précise que le PDF n’est pas disponible; elle ne fabrique pas un faux badge.
- **Compte de connexion propriétaire/chauffeur :** les API consommées créent des profils administratifs, pas un compte utilisateur associé. Les formulaires l’indiquent et n’inventent pas de champs ou de parcours d’authentification.
- **Suivi administratif :** les API ne couvrent pas la prise de contact, les restrictions, ni la régularisation des profils. La page conformité expose les constats et signale explicitement l’absence de ces actions.
- **Cartographie :** les données exposées fournissent des points et coordonnées, mais l’interface n’a pas de fond géographique réel ni de moteur cartographique; les coordonnées et limites des données sont affichées sans carte fictive.
- Les règles utilisées pour filtrer les téléversements proviennent des règles de conformité actuellement exposées par le backend. Cela ne remplace pas une validation serveur de la complétude obligatoire avant approbation.

## Tests et contrôles

- `cd web && npm test -- --watch=false` — **réussi : 9 fichiers, 40 tests**.
- `cd web && npm run build` — **réussi**. Avertissements de budget CSS non bloquants déjà présents sur plusieurs feuilles de style (`user-shell`, `users-page`, `analytics-panels`, `registry-page`); aucune erreur de build.
- Pas de script lint déclaré dans `web/package.json`.

Tests ajoutés ou adaptés : navigation vers les nouvelles sections, séparation des signalements, absence d’actions de génération de titres officiels, filtrage des types de justificatifs et affichage des données de conformité/échéances.

## Fichiers web principaux concernés

`app.routes.ts`, `app.spec.ts`, `features/users/components/user-shell/*`, `features/users/registry-page/*`, `features/users/compliance-page/*`, `features/users/notifications-page/notifications-page.ts`, `core/admin/registry-api.service.ts`, `core/admin/notification-api.service.ts`, `features/dashboard/analytics-panels/*`, `features/dashboard/dashboard-page/dashboard-page.html`.
