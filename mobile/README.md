# Mobi’501 mobile

Prototype Expo du parcours agent de contrôle terrain.

L’interface suit une direction iOS épurée : typographie système, couleurs
sémantiques qui suivent l’apparence iOS, sections simples et actions faciles à
toucher. Le style reste lisible sur Android.

Un tuk-tuk illustré roule au centre de l’écran pendant les changements d’écran
et les simulations de lecture et d’enregistrement. Les transitions restent
courtes et le mouvement est coupé lorsque l’option système « Réduire les
animations » est activée.

## Lancer l’application

Depuis ce dossier, copier puis modifier l’adresse du backend dans `.env` :

```bash
cp .env.example .env
```

Remplace `192.168.1.10` par l’adresse IP de l’ordinateur qui héberge Django,
accessible depuis le téléphone. Pour un téléphone physique, configure aussi la
racine `.env` avec `BACKEND_BIND_ADDRESS=0.0.0.0` et ajoute cette même IP à
`DJANGO_ALLOWED_HOSTS`, puis redémarre le service backend. Lance ensuite l’app :

```bash
npm install
npm start
```

## Parcours disponible

1. Se connecter avec un compte agent de contrôle (`POLICE`).
2. Simuler le scan d’un QR véhicule et d’une carte conducteur.
3. Consulter le résultat et l’avertissement de fraîcheur du registre.
4. Ajouter des infractions ou une note de terrain.
5. Enregistrer le contrôle et le consulter dans la file d’envoi.
6. Simuler, avec confirmation explicite, un accusé de réception.

Les données sont fictives. Les contrôles vivent en mémoire pendant la session :
ils ne survivent pas au redémarrage de l’application. Le lecteur caméra, le
stockage chiffré du registre, la signature appareil et la synchronisation des
contrôles ne sont pas encore branchés. L’authentification appelle l’API Django
et conserve les jetons dans SecureStore; l’accusé simulé ne contacte aucun
endpoint de synchronisation.

Le backend ne fournit pas de compte agent de démonstration. Un administrateur
doit créer un compte et lui attribuer le rôle `POLICE` dans Django Admin. Les
rôles propriétaire, chauffeur et agent municipal ne donnent pas accès à cette
application mobile.

## Points d’intégration backend

L’authentification de `src/authService.ts` utilise `POST /auth/login/`,
`GET /auth/me/` et `POST /auth/refresh/`. Elle vérifie le rôle `POLICE`, renouvelle
la paire JWT après expiration et stocke la paire dans le Keychain/Keystore via
Expo SecureStore. Le serveur ne proposant pas encore de route de déconnexion,
« Déconnexion » supprime les jetons de l’appareil.

Le parcours de contrôle utilise les types dans `src/domain.ts` et les données
de démo dans `src/mockData.ts`. `src/mockControlService.ts` isole la création
locale du contrôle et l’état d’accusé simulé. Cette couche pourra être remplacée
par la synchronisation backend quand son contrat sera confirmé.

La démo traite les instantanés de plus de 24 heures comme « à vérifier » et
ne les présente jamais comme une validation actuelle.
