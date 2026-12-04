# Mobi’501 mobile

Prototype Expo du parcours agent de contrôle terrain.

L’interface suit une direction iOS épurée : typographie système, couleurs
sémantiques qui suivent l’apparence iOS, sections simples et actions faciles à
toucher. Le style reste lisible sur Android.

Les transitions restent courtes et le mouvement est coupé lorsque l’option
système « Réduire les animations » est activée.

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
3. Consulter le résultat et l’avertissement de fraîcheur du registre. Si le réseau
   est indisponible, l’app vérifie les signatures Ed25519 avec les clés du dernier
   snapshot local.
4. Ajouter des infractions ou une note de terrain.
5. Enregistrer le contrôle et le consulter dans la file d’envoi.
6. Laisser l’app envoyer la file à la reconnexion ou demander un envoi manuel.

L’app stocke le snapshot du registre et les contrôles dans SQLite, par compte
agent. Elle garde les jetons de session dans SecureStore sur mobile et le compte
agent en cache pour restaurer une session hors ligne déjà ouverte auparavant.
La fraîcheur maximale vient de `sync/pull/`; un snapshot périmé ne produit pas un
résultat « conforme ». Les QR révoqués présents dans le snapshot sont refusés.
La saisie manuelle du token reste disponible en secours à la caméra.
Les alertes locales de synchronisation sont optionnelles et s’activent depuis
Paramètres; l’app ne demande pas la permission au démarrage.

Les infractions et la note restent conservées dans la file locale. Le contrat
actuel de `sync/push/` ne reçoit pas encore ces champs : ils ne sont donc pas
transmis au serveur. Les comptages de trafic restent en ligne et ne disposent pas
encore d’une correction ou d’une file hors ligne idempotente. Les signalements et
les notifications push nécessitent encore les endpoints backend correspondants.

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

Le parcours de contrôle utilise les types dans `src/domain.ts`. `src/offlineStore.ts`
stocke le snapshot et la file de contrôles dans SQLite. `src/offlineVerification.ts`
vérifie localement les signatures Ed25519, la révocation, le statut et l’affectation
à partir du snapshot. `src/controlService.ts` envoie les contrôles vers
`POST /api/v1/sync/push/`, qui déduplique les reprises par `client_id`.
`src/policeService.ts` couvre aussi les inspections, comptages Mobility Pulse et
notifications du policier.

Les écrans mobiles scannent les QR officiels ou permettent de coller leur token,
d’enregistrer la position GPS du contrôle ou du comptage, de consulter l’historique
serveur et de marquer les notifications comme lues. Les comptes doivent avoir le
rôle `POLICE`; les rôles propriétaire, chauffeur et agent municipal ne peuvent pas
utiliser cette application.

La démo traite les instantanés de plus de 24 heures comme « à vérifier » et
ne les présente jamais comme une validation actuelle.
