# Mobi’501 — interface web

Application Angular d’accès à l’espace d’administration Mobi’501. Les comptes
administrateur sont attribués par la commune ; cette interface ne crée pas de
compte propriétaire ou chauffeur. Les vues utilisent leurs propres templates
HTML et styles, sans rendre les templates Django.

## Démarrage local

Depuis la racine du dépôt, démarrer Django et sa base, puis dans un autre
terminal lancer Angular :

```bash
docker compose up -d --wait backend redis
docker compose exec backend python manage.py migrate
cd web
npm ci
npm start
```

Ouvrir <http://localhost:4200/>. Le serveur Angular relaie `/api/*` vers
`http://127.0.0.1:8000`, ce qui permet d’utiliser l’API sans ouvrir CORS en
développement.

## Parcours et API

- `/connexion` — `POST /api/v1/auth/login/` avec `email` et `password`, puis
  `GET /api/v1/auth/me/` pour vérifier que le rôle du compte est `ADMIN`.
- `/connexion/acces` — explique comment obtenir un compte administrateur.

Un compte d’un autre rôle est refusé et ses jetons sont supprimés. Les erreurs
de validation du serveur sont présentées près des champs concernés. Une
connexion administrateur conserve la paire JWT dans `sessionStorage` ;
l’intercepteur ajoute le jeton d’accès aux futures requêtes protégées sous
`/api/v1/`.

## Espace administrateur

- `/registre` — dossiers propriétaires, chauffeurs et véhicules, validation,
  affectations, justificatifs privés et QR signés téléchargeables en SVG.
  Les QR contiennent des jetons opaques, jamais les coordonnées ou l’identité
  en clair. Les deux types de véhicule (tuk-tuk et cyclo-pousse) utilisent le
  même parcours QR.
- `/conformite` — classement automatique des justificatifs actifs arrivant à
  échéance dans les 30 jours ou déjà expirés, avec le contact du chauffeur ou
  du propriétaire responsable. Un administrateur peut simuler un rappel,
  déposer et valider une pièce renouvelée (puis recharger le QR associé), ou
  réémettre le QR s’il n’est plus actif. Un administrateur peut aussi révoquer
  manuellement un QR après expiration et vérification de l’absence de réponse.
  Le rappel est une simulation d’interface : aucun SMS réel n’est envoyé.
- `/registre` > **Titres officiels** — consultation et cycle F14 : émission,
  téléchargement PDF privé, révocation et renouvellement. L’émission nécessite
  un modèle municipal approuvé et sa génération est asynchrone.
- `/registre` > **Signalements** — file F15, prise en charge et décision
  confirmer/classer avec motif obligatoire. Aucune sanction automatique n’est
  déclenchée. L’API fournit le nombre de preuves, pas leur consultation web.
- `/analyses` — filtres, indicateurs, heatmap, simulation et export CSV des
  données chargées. Le CSV neutralise les valeurs textuelles interprétables
  comme formules par un tableur.
- `/notifications` — lecture individuelle ou globale des notifications.
- `/assistance` — questions et historique IA avec sources et limites affichées.

Le web n’inclut pas d’espaces propriétaire/chauffeur ni de parcours policier.
Les contrôles QR et la création/synchronisation des signalements policiers
restent dans l’application mobile.

La structure est organisée par responsabilité :

- `src/app/core/auth/` — contrats API, gestion de session, erreurs et jeton ;
- `src/app/features/auth/` — pages et styles des parcours d’accès ;
- `src/app/shared/components/tuktuk-illustration/` — illustration SVG et
  mouvement contrôlable.
- `public/mobi501-logo.jpeg` — logo de l’application et favicon.

Le tuk-tuk, ses roues et les marquages de la route sont animés. La transition
entre les pages utilise l’API native View Transitions d’Angular. Les animations
respectent `prefers-reduced-motion`. La page reste contenue dans la fenêtre,
sans défilement.

## Vérification

```bash
npm run build
npm test -- --watch=false
```
