# Rapport — Dashboard et registre municipal

## Réalisé

- Espace dashboard/registre commun aux rôles municipaux, avec navigation et actions affichées selon les permissions du backend.
- Dashboard connecté aux analytics disponibles et aux listes paginées du registre : parc par type, dossiers en attente, documents actifs non expirés/expirés, contrôles et, pour l’agent municipal, documents délivrés.
- Registre avec recherche, filtres, pagination d’affichage, fiches de détail, validation, ajout de documents, gestion des affectations et émission/révocation de QR. Les modifications réussies rafraîchissent les listes.
- Aucune réponse métier n’est simulée. La palette, les polices et les composants visuels suivent le thème Angular existant. Aucun changement backend n’a été effectué pour cette partie.

## Limites des API

- Les analytics fournissent des agrégats, anomalies paginées et comptages, mais pas de séries temporelles ni de filtre par type de véhicule. La zone ne s’applique qu’aux endpoints analytics compatibles.
- Aucun endpoint de signalements, rapports, activités récentes ou d’historique d’inspection par véhicule/chauffeur n’est disponible. L’API d’inspections expose une liste municipale paginée sans filtre par sujet.
- Les photos, la zone déclarée en lecture, les fichiers de documents du registre et leur téléchargement ne sont pas inclus dans les sérialiseurs consultés.
- L’API des documents délivrés refuse actuellement l’accès aux rôles ADMIN et DECISION_MAKER ; le tableau de bord ne la consulte que pour MUNICIPAL_AGENT.
- Les listes du registre exposent la pagination, mais pas de paramètres de recherche/filtrage : la recherche et les filtres de cette interface s’appliquent aux résultats paginés chargés depuis l’API.
- Les routes de rapports décrites dans les prompts 13/14 ne sont pas présentes dans l’API effective. Ces métriques sont signalées comme indisponibles, sans appel simulé.

## Vérifications

- `npm test -- --watch=false` : 7 fichiers, 23 tests réussis.
- `npm run build -- --configuration development` : réussi.
- Prettier `--check` sur les fichiers frontend modifiés et `git diff --check` : réussis.
- Le build standard de production n’a pas pu terminer : Angular n’a pas pu récupérer la feuille Google Fonts pendant l’inlining. Aucun script lint n’est défini dans `web/package.json`.
