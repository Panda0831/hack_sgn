# Sortie des QR codes chauffeur et véhicule

Ce document décrit les sorties réellement exposées par le backend Mobi'501. Les valeurs d'exemple sont fictives et les jetons sont des placeholders non scannables.

## 1. Émission

Après approbation, le backend crée automatiquement un QR signé pour le chauffeur ou le véhicule, si aucun QR actif n'existe déjà.

Les endpoints authentifiés permettant de récupérer le QR actif sont :

```text
GET /api/v1/drivers/{driver_id}/qr/
GET /api/v1/vehicles/{vehicle_id}/qr/
```

La réponse JSON a cette forme pour un chauffeur :

```json
{
  "id": "uuid-du-qr",
  "subject_id": "uuid-du-chauffeur",
  "subject_type": "DRIVER",
  "token": "v1.<payload-base64url>.<signature-base64url>",
  "issued_at": "2026-12-04T20:00:00Z"
}
```

Pour un véhicule, la réponse a la même structure, avec `"subject_type": "VEHICLE"` et `subject_id` égal à l'identifiant du véhicule.

## 2. Contenu signé du QR

Le jeton contient une charge utile signée Ed25519. Une fois décodée, elle a cette forme :

```json
{
  "v": 1,
  "jti": "uuid-du-qr",
  "sub": "uuid-du-chauffeur-ou-vehicule",
  "typ": "DRIVER",
  "iat": "2026-12-04T20:00:00+00:00",
  "kid": "dev"
}
```

Pour un véhicule, `typ` vaut `VEHICLE`. Le jeton ne contient pas le nom, le CIN, le téléphone, l'adresse, la plaque ni les documents administratifs. Il permet au serveur de retrouver le dossier et de vérifier la signature, le statut et la révocation.

## 3. Image SVG imprimable

Les endpoints authentifiés d'image renvoient un SVG (`image/svg+xml`) contenant le QR :

```text
GET /api/v1/drivers/{driver_id}/qr/image/
GET /api/v1/vehicles/{vehicle_id}/qr/image/
```

Le QR de l'image encode une URL de vérification, pas les données personnelles :

```text
{PUBLIC_QR_BASE_URL}/verifier/driver/{token}
{PUBLIC_QR_BASE_URL}/verifier/vehicle/{token}
```

L'URL publique de base provient de `PUBLIC_QR_BASE_URL` ou, à défaut, de l'origine de la requête.

## 4. Vérification publique d'un QR individuel

```text
GET /api/v1/qr/public/driver/{token}/
GET /api/v1/qr/public/vehicle/{token}/
```

Exemple de réponse pour un chauffeur valide :

```json
{
  "subject_type": "DRIVER",
  "valid": true,
  "status": "VALID",
  "name": "Prénom Nom",
  "photo_url": "/api/v1/qr/public/drivers/{token}/photo/",
  "registration_number": null,
  "vehicle_type": null,
  "is_compliant": null
}
```

Exemple de réponse pour un véhicule valide :

```json
{
  "subject_type": "VEHICLE",
  "valid": true,
  "status": "VALID",
  "name": null,
  "photo_url": null,
  "registration_number": "TM-501-001",
  "vehicle_type": "TUK_TUK",
  "is_compliant": true
}
```

Les états possibles incluent `VALID`, `REVOKED`, `INACTIVE` et `INVALID`. La réponse publique du QR véhicule expose son statut de conformité, mais pas la date d'expiration d'un document.

## 5. Contrôle policier dans l'application mobile

L'application mobile attend d'abord le QR du véhicule, puis celui du chauffeur. Elle envoie les deux jetons signés :

```text
POST /api/v1/qr/verify/
```

Corps de la requête :

```json
{
  "vehicle_token": "v1.<payload-base64url>.<signature-base64url>",
  "driver_token": "v1.<payload-base64url>.<signature-base64url>"
}
```

Réponse :

```json
{
  "result": "COMPLIANT",
  "vehicle_id": "uuid-du-vehicule",
  "driver_id": "uuid-du-chauffeur",
  "reason_codes": [],
  "checked_at": "2026-12-04T20:05:00Z"
}
```

`result` peut être `COMPLIANT`, `NON_COMPLIANT` ou `UNKNOWN`. Les motifs éventuels sont retournés dans `reason_codes`.

## Limite actuelle concernant l'échéance

La date d'expiration du certificat ou de l'autorisation d'exploitation n'est pas incluse dans le jeton signé, la réponse publique du QR véhicule ni la réponse de vérification mobile ci-dessus. L'autocollant imprimé par l'interface municipale peut afficher cette date à partir du document actif du dossier, mais l'écran de résultat mobile ne la reçoit pas encore de ces API.
