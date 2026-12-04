# MOBI'501 — Partie 1/4 : Dashboard et registre

Tu es un développeur frontend senior Angular, TypeScript et UX/UI. Complète uniquement le périmètre de cette partie dans l’espace administratif existant.

## 1. Analyse de l'existant

Avant de commencer :

- Inspecte intégralement le frontend existant.
- Analyse le design, les couleurs, la typographie, les espacements, les icônes et les composants existants.
- Analyse le layout, la sidebar, la topbar et les conventions de navigation.
- Identifie les composants réutilisables.
- Consulte les contrats API, Swagger/OpenAPI, `API_ACTUAL_RESPONSES.md`, `Mobi501_API_PAR_ROLE_v2.md` et les prompts 13 et 14.
- Identifie les endpoints réellement disponibles pour l'administration municipale.

## 2. Contraintes principales

- Travaille uniquement sur le frontend Angular.
- Ne modifie pas le backend.
- Ne change pas le design existant.
- Ne crée pas une nouvelle identité visuelle.
- Réutilise les composants, services et layouts existants.
- Respecte les conventions techniques du projet.
- Ne remplace pas les fonctionnalités déjà opérationnelles.
- Consomme les véritables API du backend.
- N'invente aucun endpoint ni aucune réponse JSON.
- N'utilise aucune donnée statique ou fictive pour simuler une fonctionnalité opérationnelle.
- Respecte les permissions définies par le backend.

Toutes les nouvelles pages doivent donner l'impression d'avoir été conçues en même temps que les pages existantes.

## 3. Espace administratif unifié

Regroupe les fonctionnalités de l'administrateur, de l'agent municipal et du décideur municipal dans le même espace administratif.

Conserve le layout existant et complète la navigation selon les permissions de l'utilisateur connecté.

Organise harmonieusement les fonctionnalités dans les catégories suivantes.

### Vue d'ensemble

**Dashboard municipal :**

- Nombre total de véhicules.
- Nombre de tuk-tuk et cyclo-pousse.
- Nombre de propriétaires et chauffeurs.
- Dossiers en attente de validation.
- Taux de conformité.
- Documents valides et expirés.
- Certificats et autorisations délivrés.
- Contrôles effectués.
- Signalements en attente et résolus.
- Anomalies détectées.
- Graphiques d'évolution.
- Activités récentes.
- Filtres par zone, période et type de véhicule.

Utilise les données réellement retournées par les API analytics.

### Gestion du registre

**Propriétaires :**

- Liste, recherche, filtres et pagination.
- Fiche détaillée.
- Véhicules possédés.
- Documents administratifs.
- Statut du dossier.
- Historique disponible.

**Chauffeurs :**

- Liste, recherche, filtres et pagination.
- Informations personnelles et photo.
- Justificatifs.
- Certificat de capacité.
- QR Code personnel.
- Véhicules associés.
- Historique des associations et relèves.

**Véhicules :**

- Liste des tuk-tuk et cyclo-pousse.
- Recherche et filtres.
- Photos et informations détaillées.
- Propriétaire.
- Chauffeurs associés.
- Zone d'exploitation.
- Autorisation d'exploitation.
- QR Code.
- Statut administratif.
- Historique des contrôles et signalements.

**Associations :**

- Relations entre chauffeurs et véhicules.
- Associations actives et terminées.
- Dates et historique.
- Gestion des associations selon les permissions disponibles.

## 4. Harmonie visuelle

Accorde une importance particulière à la cohérence visuelle de l'ensemble.

- Conserve exactement la palette de couleurs existante.
- Respecte les tailles de police et la hiérarchie typographique.
- Réutilise les boutons, cartes, tableaux et formulaires existants.
- Harmonise les marges et espacements.
- Utilise les mêmes bordures, ombres et arrondis.
- Respecte la bibliothèque d'icônes déjà utilisée.
- Harmonise les graphiques avec le thème existant.
- Évite les couleurs excessives et les éléments décoratifs inutiles.
- Évite les pages surchargées.
- Utilise des onglets pour organiser les fiches détaillées.
- Regroupe les menus de la sidebar par catégories.
- Conserve une navigation intuitive.
- Assure la cohérence entre toutes les pages.
- Respecte le responsive design existant.

Ne transforme pas l'interface en un assemblage de composants provenant de styles différents.

## 5. Consommation des API

Pour chaque fonctionnalité :

- Identifie l'endpoint réel.
- Vérifie la méthode HTTP.
- Vérifie les paramètres et le payload.
- Vérifie la structure de la réponse.
- Crée ou réutilise les interfaces TypeScript.
- Crée ou réutilise les services Angular.
- Connecte les composants aux services.
- Respecte la pagination backend.
- Respecte les filtres backend.
- Gère les uploads et téléchargements.
- Respecte les permissions par rôle et par objet.
- Rafraîchis les données après chaque opération réussie.

Réutilise les mécanismes d'authentification JWT, les guards et les intercepteurs existants.

Évite les appels HTTP inutiles et les duplications de services.

Si une API nécessaire est absente, documente le blocage et affiche un état approprié. Ne modifie pas le backend et ne simule pas une réussite.

## 6. Expérience utilisateur

Chaque page doit gérer correctement :

- Le chargement.
- Les skeleton loaders.
- Les erreurs API.
- Les listes vides.
- La recherche.
- La pagination.
- Les filtres.
- Les confirmations d'actions sensibles.
- Les messages de réussite.
- Les erreurs de validation.
- Les accès non autorisés.
- Les problèmes de connexion.

Tous les boutons visibles doivent avoir une véritable fonctionnalité.

Évite les boutons décoratifs, les liens morts et les pages incomplètes.

L'interface doit être entièrement en français.


## Validation de cette partie

Vérifie les routes, menus, formulaires, permissions, appels API réels et la cohérence visuelle du périmètre. Exécute le build, les tests et le lint disponibles. Corrige les erreurs. Documente les résultats réels et blocages dans `ADMIN_FRONTEND_REPORT.md` sans écraser les résultats des autres parties. Ne déclare aucun test non exécuté comme réussi.

Préserve les fonctionnalités des autres parties. Ne développe pas leur périmètre à leur place ; réutilise leurs services si disponibles et documente les dépendances.
