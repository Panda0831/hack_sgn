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
2. Autoriser la caméra puis scanner le QR du véhicule et celui du conducteur.
3. Consulter le résultat et l’avertissement de fraîcheur du registre.
4. Ajouter des infractions ou une note de terrain.
5. Enregistrer le contrôle et le consulter dans la file d’envoi.
6. Simuler, avec confirmation explicite, un accusé de réception.

Les données de démonstration vivent en mémoire pendant la session. Le lecteur
QR utilise la caméra avec l’autorisation explicite de l’appareil; la saisie
manuelle du token reste disponible en secours. L’authentification appelle l’API
Django et conserve les jetons dans SecureStore sur mobile, ou dans le stockage
du navigateur pour la version web. Un contrôle issu de vrais QR signés peut
être envoyé au backend; les contrôles de démonstration restent locaux.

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

Le parcours de contrôle utilise les types dans `src/domain.ts`. `src/controlService.ts`
envoie les contrôles hors ligne vers `POST /api/v1/sync/push/` et renouvelle
automatiquement le JWT après expiration. `src/policeService.ts` couvre aussi la
vérification QR, les inspections, le snapshot de synchronisation, les comptages
Mobility Pulse et les notifications du policier.

Les écrans mobiles scannent les QR officiels ou permettent de coller leur token,
d’enregistrer
la position GPS du contrôle ou du comptage, de consulter l’historique serveur
et de marquer les notifications comme lues. Les données de démonstration restent
disponibles comme solution de secours et ne sont pas envoyées au serveur.

La démo traite les instantanés de plus de 24 heures comme « à vérifier » et
ne les présente jamais comme une validation actuelle.
