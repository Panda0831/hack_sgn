# Mobi’501

Le socle Django REST Framework utilise PostGIS pour les données géographiques. Docker Compose lance Django, Angular, PostgreSQL/PostGIS, Redis, un worker Celery et Celery Beat.

## Démarrage local

Depuis la racine du dépôt, copier `.env.example` dans `.env`. Renseigner `DJANGO_SECRET_KEY` et `POSTGRES_PASSWORD` avec deux valeurs distinctes générées par `openssl rand -hex 32`.

```bash
docker compose up -d --build --wait
docker compose exec backend python manage.py migrate
docker compose exec backend python manage.py loaddata core_demo
```

Angular affiche l’état du service sur <http://localhost:4200/>. La sonde publique est disponible sur <http://localhost:8000/api/v1/health/>. La démo de Swagger, les droits d’accès et les résultats des tests figurent dans le [rapport Core](docs/validation/core.md).

Le site Django d’origine reste accessible sur <http://localhost:8000/>. La commande facultative `seed` charge ses projets fictifs. À la création des comptes de démonstration, elle accepte `DEMO_PASSWORD` et `DEMO_ADMIN_PASSWORD` dans son environnement. Sans valeur, le compte correspondant reçoit un mot de passe inutilisable.

## Ce qui est déjà câblé

| Brique | Où regarder |
| --- | --- |
| Landing page (hero, marquee, stats, services, œuvres, méthode, contact) | `templates/core/landing.html` |
| UI kit (boutons, champs, alertes, cartes, tags, toolbar, nav, footer) | `static/css/components.css` |
| Design tokens (couleurs, rayons, typographies, espacements) | `static/css/tokens.css` |
| Motion design (révélations, stagger, magnetic, tilt, halo curseur) | `static/js/motion.js`, `static/css/motion.css` |
| Auth + sessions (inscription, login, logout, profil, mot de passe) | `apps/accounts/` |
| CRUD de démo (`Project`) avec recherche, filtre et permissions | `apps/projects/` |
| Données de démo (idempotentes) | `apps/core/management/commands/seed.py` |
| Réglages locaux (PostGIS, langue FR, timezone, redirects) | `config/settings.py` |

Routes utiles :

- `/` — landing page
- `/projets/` — liste, recherche et filtre
- `/projets/nouveau/` — création (connexion requise)
- `/compte/connexion/` , `/compte/inscription/` , `/compte/profil/`
- `/admin/` — administration Django

---

## Mission pour la personne qui reprend le code : créer une API REST

Le projet a déjà un backend Django utilisé par ses propres templates : comptes,
sessions et CRUD de projets. **La mission est d’ajouter une API REST pour qu’un
frontend séparé puisse utiliser ces fonctionnalités**, sans remplacer ni casser
les pages Django existantes.

### Ce que j’attends

- Utiliser Django REST Framework et organiser l’API sous `/api/v1/`.
- Exposer les fonctions principales des comptes :
  - inscription ;
  - connexion et déconnexion avec une authentification adaptée à un frontend
    séparé (proposer une solution par jeton, idéalement JWT, et confirmer le
    choix avant de la mettre en place) ;
  - récupération du compte actuellement connecté.
- Exposer les projets :
  - liste et détail ;
  - création, modification et suppression ;
  - recherche, filtre par statut et pagination.
- Conserver les règles de permissions existantes : un utilisateur ne peut
  modifier ou supprimer que ses propres projets ; le staff garde les droits
  prévus par l’application.
- Renvoyer des réponses JSON cohérentes, valider les entrées et fournir des
  erreurs explicites.
- Configurer CORS de façon restrictive pour autoriser le frontend prévu, sans
  ouvrir l’API à toutes les origines par défaut.
- Ajouter des tests pour les endpoints, l’authentification, les permissions et
  les erreurs courantes.
- Documenter comment lancer l’API, s’authentifier et appeler les endpoints.

### Critères pour considérer la mission terminée

1. Les routes API sont séparées des routes HTML existantes.
2. Les endpoints peuvent être essayés indépendamment du frontend.
3. Les tests passent avec `python manage.py test`.
4. Les migrations et dépendances nécessaires sont incluses et documentées.
5. Les secrets, identifiants de démonstration et origines CORS de production ne
   sont pas codés en dur.
6. Le README indique les URLs, méthodes HTTP, données attendues et exemples de
   réponses.

Avant de modifier le modèle `Project` ou le fonctionnement des comptes, vérifier
avec moi que le changement est nécessaire. Le frontend séparé sera branché sur
cette API ; il n’est pas demandé de refaire l’interface Django.

---

## Ajouter du motion design

Le moteur lit des attributs dans le HTML — pas besoin d'écrire de JavaScript :

```html
<h2 data-motion="fade-up">Titre révélé au scroll</h2>

<div data-motion-stagger="100">
  <div data-motion="fade-up">Carte 1</div>
  <div data-motion="fade-up">Carte 2</div>
</div>

<button data-magnetic>Survole-moi</button>
<article data-tilt>Carte qui suit le curseur</article>
<section data-cursor-glow>Halo qui suit la souris</section>
```

Presets disponibles : `fade-up` (défaut), `fade-in`, `slide-left`, `scale-in`.
Options : `data-motion-delay="120"` et `data-motion-duration="900"` (millisecondes).

Pour une animation ponctuelle depuis ton propre JS :

```js
HackMotion.animate(document.querySelector(".toast"), "scale-in", { delay: 200 });
```

`prefers-reduced-motion: reduce` est respecté automatiquement : tout devient
visible sans animation.

---

## Personnaliser rapidement

1. **Marque** : modifications `NOVEM`, `hello@novem.studio` dans
   `templates/components/nav.html` et `templates/components/footer.html`.
2. **Couleurs** : change `--accent`, `--violet`, `--bg` dans `static/css/tokens.css`.
3. **Contenu de la landing** : `templates/core/landing.html`.
4. **Modèle métier** : remplace `apps/projects/models.py` par tes champs, puis :

   ```bash
   python manage.py makemigrations
   python manage.py migrate
   ```

5. **Formulaire de contact** : il journalise uniquement la réception
   et affiche un message Django. Pour envoyer de vrais e-mails, édite
   `LandingView.form_valid` dans `apps/core/views.py` et configure `EMAIL_*`
   dans `config/settings.py`.

### Le UI kit en un coup d'œil

```html
<a class="btn btn--primary btn--large">Action ↗</a>
<span class="badge">Nouveau</span>
<div class="card">…</div>
<input class="input" placeholder="…" />
<div class="alert alert--success">…</div>
<div class="empty-state">…</div>
```

Les champs de formulaire n'ont pas besoin de classe : le composant
`templates/components/field.html` et `components.css` s'en occupent.

---

## Vérifications

```bash
docker compose exec backend python manage.py check
docker compose exec backend pytest
```

---

## Passer en production (plus tard)

Le template est volontairement *local first*. Pour déployer :

- définir `DJANGO_SECRET_KEY`, `DJANGO_DEBUG=0` et `DJANGO_ALLOWED_HOSTS` ;
- `DEBUG=False` impose `python manage.py collectstatic` ;
- supprimer ou protéger les comptes de démo créés par `seed`.

---

## Arborescence

```
config/          réglages, URLs, WSGI/ASGI
apps/core/       landing, formulaire de contact, commande seed
apps/accounts/   inscription, login, logout, profil, mot de passe
apps/projects/   modèle Project + CRUD complet
templates/       base, composants, pages
static/css/      tokens, base, composants, motion, landing
static/js/       moteur motion + interactions
```

Bon hackathon. ⚡
