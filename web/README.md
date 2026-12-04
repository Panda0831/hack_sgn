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
