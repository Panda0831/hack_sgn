# FANTARO 501 — Le registre de confiance du transport urbain de Tamatave

> **Hackathon Smart Mobility 501 — Grand Salon du Numérique Tamatave**
> *Recenser, réguler, anticiper* · Stack **Django + Angular** · Prototype d'aide à la décision pour la Commune urbaine de Toamasina
>
> *Fantaro* (du malgache *fantatra*, « connu ») : « fais-le connaître ». Le nom résume la mission : **chaque véhicule, chaque conducteur, chaque décision devient connu, vérifiable et traçable.**

---

## Sommaire

1. [Pitch en 30 secondes](#1-pitch-en-30-secondes)
2. [Positionnement stratégique unique](#2-positionnement-stratégique-unique)
3. [Acteurs et rôles](#3-acteurs-et-rôles)
4. [Fonctionnalités détaillées (8 besoins + améliorations)](#4-fonctionnalités-détaillées)
5. [Architecture de confiance et de traçabilité](#5-architecture-de-confiance-et-de-traçabilité)
6. [Architecture technique](#6-architecture-technique)
7. [Diagrammes UML complets](#7-diagrammes-uml-complets)
8. [Atomicité : données et transactions](#8-atomicité--données-et-transactions)
9. [Intelligence artificielle et analyse](#9-intelligence-artificielle-et-analyse)
10. [Sécurité et protection des données](#10-sécurité-et-protection-des-données)
11. [Stack technique détaillée](#11-stack-technique-détaillée)
12. [Arborescence du projet](#12-arborescence-du-projet)
13. [Code clé prêt à l&#39;emploi](#13-code-clé-prêt-à-lemploi)
14. [API REST — endpoints](#14-api-rest--endpoints)
15. [Plan d&#39;exécution 48 h](#15-plan-dexécution-48-h)
16. [Scénario de démonstration au jury](#16-scénario-de-démonstration-au-jury)
17. [Modèle de déploiement réaliste à Tamatave](#17-modèle-de-déploiement-réaliste-à-tamatave)
18. [Correspondance avec la grille du jury](#18-correspondance-avec-la-grille-du-jury)
19. [Risques et parades](#19-risques-et-parades)

---

## 1. Pitch en 30 secondes

> Aujourd'hui, Tamatave ne sait pas combien de cyclo-pousse et de tuk-tuk circulent, ni qui les conduit, ni si leurs papiers sont valides.
> **FANTARO 501** donne à chaque véhicule et à chaque conducteur une **identité numérique signée** (QR infalsifiable + code court `501-XXXX-C`), permet aux agents de **contrôler en 3 secondes même sans réseau**, **nettoie automatiquement le registre** (doublons, incohérences), affiche **où sont les véhicules**, et propose au conseil municipal un **quota recommandé et une prévision de saturation**, avec un **simulateur de scénarios**.
> Chaque action est inscrite dans un **journal scellé et vérifiable** : personne, pas même l'administrateur, ne peut modifier l'historique sans que cela se voie.
> L'IA **recommande**, l'autorité **décide**.

---

## 2. Positionnement stratégique unique

La plupart des équipes livreront « un CRUD + un QR code + un tableau de bord ». FANTARO se différencie sur **5 idées fortes**, toutes alignées sur la problématique :

| # | Idée différenciante                                                                                         | Pourquoi c'est fort pour le jury                                                                                                                 |
| - | ------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------ |
| 1 | **QR signé cryptographiquement (Ed25519) + vérification 100 % hors ligne**                            | Répond directement à « contrôler là où le réseau est faible » et à la sécurité (anti-falsification d'autocollants).                   |
| 2 | **Journal d'audit chaîné par hachage + sceau quotidien (racine de Merkle signée)**                   | Traçabilité prouvable : on peut *démontrer* devant le jury qu'une modification frauduleuse est détectée.                                  |
| 3 | **« Les contrôles comme capteurs »** : chaque scan géolocalisé alimente la carte de répartition   | Résout le problème « savoir où circulent les véhicules » **sans GPS embarqué** ni coût matériel.                                  |
| 4 | **Simulateur de quotas « What-if » + indicateur de suffisance des données**                          | Aide à la décision honnête : la prévision dit elle-même quand elle n'est pas fiable (exigence « sous réserve de données suffisantes »). |
| 5 | **Le passager devient vérificateur** : scan public du QR → « véhicule autorisé ✓ » + signalement | Effet réseau : des milliers de contrôles citoyens gratuits, plus de sécurité pour les passagers.                                             |

Améliorations complémentaires (bonus si le temps le permet) :

- **Assistant décisionnel en langage naturel** (français / malgache) sur des fonctions analytiques **whitelistées** (pas de SQL libre).
- **Code court vérifiable à l'oral** `501-TK-0042-7` (chiffre de contrôle Damm) : un agent peut vérifier par SMS/appel radio sans caméra.
- **Rapport automatique pour le conseil municipal** (PDF hebdomadaire).
- **Indice de santé du registre** (qualité des données en %).
- **Contrôles ciblés intelligents** : l'application propose aux agents les zones et créneaux où le risque de non-conformité est le plus élevé.

**Principe directeur (à répéter au jury)** : *« Nous ne digitalisons pas le transport, nous rendons la ville capable de le gouverner. »*

---

## 3. Acteurs et rôles

| Rôle                 | Description                                | Droits principaux                                                                            |
| --------------------- | ------------------------------------------ | -------------------------------------------------------------------------------------------- |
| `SUPERADMIN`        | Équipe technique de la commune            | Gestion utilisateurs, clés, paramètres. **Ne peut pas modifier le journal d'audit.** |
| `AGENT_ENROLEMENT`  | Agent au guichet / campagne de recensement | Créer/compléter personnes, véhicules, documents ; émettre QR                             |
| `AGENT_CONTROLE`    | Agent de police municipale sur le terrain  | Scanner, consulter fiche, enregistrer contrôle/infraction (hors ligne)                      |
| `ANALYSTE`          | Service transport / urbanisme              | Tableaux de bord, traitement des doublons et anomalies, scénarios                           |
| `DECIDEUR`          | Maire, adjoint, conseil                    | Tableaux de bord synthétiques, validation des quotas, rapports                              |
| `AUDITEUR`          | Contrôle interne, inspection              | Lecture seule du journal d'audit + vérification de l'intégrité                            |
| `CITOYEN` (anonyme) | Passager, habitant                         | Vérification publique minimale d'un QR, signalement                                         |

---

## 4. Fonctionnalités détaillées

Organisées selon la chaîne de valeur officielle : **Connaître → Contrôler → Comprendre → Réguler/Anticiper**, plus un socle commun.

### Étape 1 — CONNAÎTRE

#### F1. Connaître le parc (registre centralisé)

**Objectif ville** : vue complète et à jour des véhicules, propriétaires et conducteurs.

Fonctions :

- **Import du jeu de données fourni** (CSV/Excel/JSON) via un *pipeline d'ingestion* :
  1. Chargement en table de transit (`staging`) sans perte.
  2. Validation par règles (formats CIN, dates, plaques, champs obligatoires).
  3. Normalisation (noms, téléphones, plaques).
  4. **Rapport d'ingestion** : lignes OK / corrigées / rejetées / suspectes, téléchargeable.
  5. Fusion dans le registre officiel avec traçabilité (`source = IMPORT_2026_12`).
- **Enrôlement guichet** (formulaire Angular multi-étapes) : Personne → rôle (propriétaire/conducteur) → véhicule → documents → photo → émission QR.
- **Historique complet** : propriétés successives d'un véhicule, affectations conducteur/véhicule datées.
- **Fiche 360°** d'un véhicule : propriétaire actuel, conducteurs affectés, documents, contrôles, anomalies, chronologie d'audit.
- **Recherche multicritère tolérante aux fautes** (nom approximatif, plaque partielle, code 501).

Amélioration proposée :

- **Gestion des coopératives/associations** de cyclo-pousse comme propriétaires (entité `Organisation`) : la réalité locale est souvent collective.
- **Mode « campagne de recensement »** : l'agent enrôle sur le terrain en hors ligne, synchronisation ensuite.
- **Statut de complétude** de chaque fiche (barre 0–100 %) qui pousse à compléter les données manquantes.

#### F2. Identifier chaque acteur sans ambiguïté

Fonctions :

- **Identifiant unique interne** : UUID v7 (triable dans le temps).
- **Identifiant public lisible** : `501-{TYPE}-{NUMÉRO}-{CHIFFRE_CONTRÔLE}`
  - `501-CP-0123-4` (cyclo-pousse), `501-TK-0042-7` (tuk-tuk), `501-CD-1088-2` (conducteur).
  - Chiffre de contrôle **algorithme de Damm** → détecte 100 % des erreurs de saisie d'un chiffre et des inversions adjacentes.
- **QR Code signé** sur autocollant véhicule + **carte conducteur** (QR + photo).
- **Double scan** au contrôle : véhicule + conducteur → vérifie que l'affectation est valide.
- **Identité forte de la personne** : CIN stockée chiffrée + index aveugle (HMAC) pour la recherche d'unicité sans exposer la CIN.

Amélioration :

- **Autocollant anti-transfert** : le QR contient l'empreinte de la plaque et du numéro de châssis/cadre ; si le QR est collé sur un autre véhicule, l'agent le voit immédiatement.
- **Rotation de QR** (version) lors de chaque renouvellement : un ancien autocollant devient automatiquement « périmé ».

### Étape 2 — CONTRÔLER

#### F3. Vérifier la conformité

Fonctions :

- **Moteur de règles de conformité** paramétrable (les règles officielles sont fournies par les organisateurs) :
  - Certificat de capacité valide à la date du contrôle.
  - Autorisation d'exploitation valide, non suspendue, pour la **zone** concernée.
  - Conducteur affecté au véhicule.
  - Véhicule non révoqué / non signalé volé.
- Résultat normalisé en 3 états : **🟢 CONFORME / 🟠 À RÉGULARISER (expire < 30 j, pièce manquante) / 🔴 NON CONFORME**, avec **motifs explicites**.
- **Alertes d'expiration** : liste des documents expirant dans 7/30/60 jours, SMS de rappel (simulé dans le prototype).

Amélioration :

- **Règles versionnées** : chaque contrôle garde la version des règles appliquées → si la réglementation change, l'historique reste juste.
- **Simulation de règle** : l'analyste peut tester « si l'on exige X, combien de véhicules deviennent non conformes ? »

#### F4. Contrôler sur le terrain (même sans réseau)

Fonctions (application **Angular PWA** installable sur Android bas de gamme) :

- Scan QR via caméra → **vérification de la signature hors ligne** avec la clé publique embarquée.
- **Mini-registre local chiffré** (IndexedDB) de la zone de l'agent : statuts, dates d'expiration, photo conducteur basse résolution.
- **Liste de révocation** synchronisée par deltas (quelques Ko).
- Saisie du contrôle (résultat, infractions, photo, position GPS) **enregistrée localement**, **signée par la clé de l'appareil**, mise en file d'attente.
- **Synchronisation automatique** dès qu'un réseau est disponible, idempotente (aucun doublon même si l'envoi est répété).
- Saisie manuelle du code court `501-XXXX-C` si le QR est abîmé.
- Indicateur de **fraîcheur des données** : « Registre local mis à jour il y a 2 h ».

Amélioration :

- **Repli SMS** (perspective de déploiement) : l'agent envoie `V 501TK00427` à un numéro court → réponse SMS « CONFORME jusqu'au 12/05/2027 ».
- **Mode « contrôle ciblé »** : carte des zones prioritaires du jour.

### Étape 3 — COMPRENDRE

#### F5. Fiabiliser l'information (doublons, anomalies, incohérences)

Fonctions :

- **Détection de doublons de personnes** :
  - Normalisation adaptée aux noms malgaches (minuscules, suppression accents, `y` final ↔ `i`, tokens triés car l'ordre nom/prénoms varie).
  - Blocage (*blocking*) par année de naissance + initiales pour limiter les comparaisons.
  - Similarité Jaro-Winkler / token-set (RapidFuzz) + concordance date de naissance + téléphone + CIN.
  - Score 0–100 → **file de revue humaine** (fusionner / distinguer). Jamais de fusion automatique silencieuse.
- **Doublons de véhicules** : plaque normalisée, châssis, photo.
- **Graphe d'identité** : composantes connexes (même téléphone, même CIN, même adresse) → révèle des prête-noms.
- **Règles d'incohérence** (liste dans la section 9).
- **Indice de santé du registre** : % fiches complètes, % sans anomalie, nb doublons ouverts.

#### F6. Voir la répartition

Fonctions :

- **Carte interactive** (MapLibre/Leaflet) par **arrondissement / fokontany** ou par **grille hexagonale H3** si les limites ne sont pas disponibles.
- Trois couches :
  1. **Déclaré** : zone d'exploitation des autorisations.
  2. **Observé** : positions des contrôles (« les contrôles comme capteurs »).
  3. **Signalé** : signalements citoyens.
- Indicateurs par zone : nb véhicules, **véhicules / 1 000 habitants**, taux de conformité, taux de saturation.
- Filtres : type (CP/TK), statut, période, heure de la journée.

Amélioration :

- **Carte de chaleur horaire** (animation 6h → 22h) pour identifier les pics.
- **Écart déclaré / observé** : zones où beaucoup de véhicules sont observés sans autorisation pour cette zone.

### Étape 4 — RÉGULER, ANTICIPER

#### F7. Éclairer la régulation (quotas)

Fonctions :

- **Calcul d'un quota recommandé** par zone et par type (modèle détaillé en section 9).
- **Simulateur « What-if »** : curseurs (population, taux de déplacement, part modale, courses/jour/véhicule, revenu minimal viable) → résultat instantané.
- **Comparaison scénarios** côte à côte, sauvegardés et **tracés dans l'audit**.
- **Workflow de décision** : recommandation (système) → proposition (analyste) → **décision (décideur, signée)**. La valeur décidée peut différer de la recommandation, avec justification obligatoire.

#### F8. Anticiper (évolution et saturation)

Fonctions :

- Prévision du parc à 6/12/24 mois avec **intervalle de confiance**.
- **Date estimée de saturation** par zone (croisement prévision × capacité).
- **Indicateur de suffisance des données** :
  - 🔴 < 12 points mensuels : tendance indicative seulement.
  - 🟠 12–24 points : modèle simple (tendance linéaire / Holt).
  - 🟢 > 24 points : modèle saisonnier (Holt-Winters / Prophet).
- **Alertes précoces** : « Le secteur Bazary Be atteindra 90 % de sa capacité dans ~5 mois ».

### Socle commun et modules transverses

#### F9. Journal d'audit scellé (traçabilité)

Détaillé en section 5.

#### F10. Vérification citoyenne publique

- URL encodée dans le QR : `https://verif.fantaro501.mg/v/<token>` → page minimale : type, code public, **statut** (✓ autorisé jusqu'au …), photo du conducteur affecté (optionnel, avec consentement), **aucun nom ni CIN**.
- Bouton **Signaler** (motif, photo facultative). Anti-abus : limitation de débit + captcha léger.

#### F11. Assistant décisionnel (IA)

- Questions en français/malgache : « Combien de tuk-tuk sans autorisation valide à Tanambao ? »
- Le LLM traduit la question en **appel d'une fonction analytique autorisée** (`compter_vehicules(type, zone, statut)`), jamais en SQL libre → zéro risque d'injection ou de fuite.
- Réponse avec le **chiffre, la source et la date des données**. Fonctionne sans LLM (formulaire de requêtes prédéfinies) si l'API n'est pas joignable.

#### F12. Rapports

- PDF hebdomadaire « État du transport urbain » (WeasyPrint) : chiffres clés, carte, anomalies, alertes, quotas.
- Exports CSV pour les services.

---

## 5. Architecture de confiance et de traçabilité

La confiance repose sur **4 couches** complémentaires :

```mermaid
flowchart TB
    subgraph C1["Couche 1 — Identité infalsifiable"]
        A1["QR signé Ed25519<br/>clé privée serveur (HSM/fichier chiffré)"]
        A2["Code court 501 + chiffre de Damm"]
        A3["Empreinte plaque + châssis dans le QR"]
    end
    subgraph C2["Couche 2 — Preuve des actions terrain"]
        B1["Clé Ed25519 par appareil agent"]
        B2["Contrôle signé + UUID v7 + horodatage"]
        B3["Sync idempotente"]
    end
    subgraph C3["Couche 3 — Journal scellé"]
        D1["EvenementAudit append-only<br/>hash = SHA256(hash_prec || evt)"]
        D2["Trigger PostgreSQL : UPDATE/DELETE interdits"]
        D3["Sceau quotidien : racine Merkle signée + publiée"]
    end
    subgraph C4["Couche 4 — Gouvernance humaine"]
        E1["RBAC + 2FA décideurs"]
        E2["Décisions signées + justification"]
        E3["Rôle Auditeur + endpoint de vérification d'intégrité"]
    end
    C1 --> C2 --> C3 --> C4
```

### 5.1 QR signé (format `FT1`)

```
FT1.<base64url(payload)>.<base64url(signature)>
```

Payload compact (JSON canonique, clés courtes, **aucune donnée personnelle en clair**) :

```json
{
  "k": "2026-12-A",          // identifiant de la clé (rotation)
  "c": "501-TK-0042-7",      // code public
  "t": "TK",                 // type
  "p": "a3f9c1",             // 6 premiers hex de SHA256(plaque|châssis)
  "ae": "2027-06-30",        // fin autorisation d'exploitation
  "z": "ARR-3",              // zone autorisée
  "v": 2,                    // version du QR (incrémentée à chaque réémission)
  "i": 1764770000            // émis le (epoch)
}
```

- **Vérification hors ligne** : signature valide + `v` ≥ version minimale connue + code absent de la liste de révocation + date `ae` non dépassée.
- **Vérification en ligne** : en plus, statut temps réel en base.
- **Rotation des clés** : `k` identifie la clé ; l'application embarque toutes les clés publiques actives.

### 5.2 Contrôles signés par appareil

À l'activation d'un appareil, la PWA génère une paire Ed25519 (libsodium), **la clé privée reste dans l'appareil**, la clé publique est enregistrée côté serveur (entité `Appareil`). Chaque contrôle est signé : le serveur peut prouver **quel appareil, quel agent, quand** — et rejeter tout contrôle forgé.

### 5.3 Journal d'audit chaîné

Chaque événement métier (création, modification, décision, fusion de doublon, émission/révocation de QR, connexion sensible) produit un `EvenementAudit` :

```
hash_n = SHA256( hash_{n-1} || seq || horodatage || acteur || action || entité || sha256(diff) )
```

- **Insertion sérialisée** avec `pg_advisory_xact_lock` dans la même transaction que l'action métier → *l'action et sa trace sont atomiques*.
- **Trigger PostgreSQL** qui interdit `UPDATE` et `DELETE` sur la table d'audit (même pour l'admin applicatif).
- **Sceau quotidien** : à minuit, Celery calcule la **racine de Merkle** des événements du jour, la signe et la publie (page publique + PDF affichable en mairie). Toute altération ultérieure casse la racine publiée.
- **Endpoint `/api/audit/verify/`** : recalcule la chaîne et renvoie le premier maillon corrompu. **Démo jury : on modifie une ligne directement en SQL (trigger désactivé) → la vérification la détecte immédiatement.**

### 5.4 Cycle de vie des documents (traçabilité métier)

Aucune suppression physique : les entités ont des statuts et des périodes de validité (`date_debut`, `date_fin`). On peut toujours répondre à la question : **« Qui conduisait ce véhicule, avec quels papiers, le 14 mars à 10 h ? »**

---

## 6. Architecture technique

```mermaid
flowchart LR
    subgraph Clients
        W["Angular Web<br/>Back-office & Décideurs"]
        P["Angular PWA Agent<br/>hors ligne (IndexedDB)"]
        V["Page publique<br/>vérification citoyenne"]
        S["Passerelle SMS/USSD<br/>(perspective)"]
    end
    subgraph Backend["Django 5 + DRF"]
        API["API REST /api/v1"]
        AUTH["Auth JWT + RBAC + 2FA"]
        REG["Registre"]
        CTRL["Contrôle & Sync"]
        QA["Qualité des données"]
        ANA["Analyse & Prévision"]
        AUD["Audit scellé"]
        AI["Assistant IA<br/>(fonctions whitelistées)"]
    end
    subgraph Workers["Celery + Redis"]
        J1["Dédoublonnage nocturne"]
        J2["Détection anomalies"]
        J3["Prévisions"]
        J4["Sceau Merkle quotidien"]
        J5["Rapports PDF / alertes"]
    end
    DB[("PostgreSQL 16 + PostGIS<br/>pgcrypto")]
    FS[("Stockage fichiers<br/>MinIO / disque chiffré")]
    W --> API
    P --> API
    V --> API
    S --> API
    API --> AUTH
    API --> REG & CTRL & QA & ANA & AUD & AI
    REG & CTRL & QA & ANA & AUD --> DB
    REG --> FS
    Workers --> DB
```

**Choix structurants** :

- **Monolithe modulaire Django** (apps séparées) : rapide à développer en 48 h, simple à déployer pour une commune.
- **PostGIS** : requêtes spatiales natives (véhicules par fokontany, densité).
- **Celery** : tâches lourdes hors requête HTTP.
- **Une seule base Angular** avec deux points d'entrée : back-office et PWA agent (lazy-loaded routes).

---

## 7. Diagrammes UML complets

### 7.1 Diagramme de cas d'utilisation

```mermaid
flowchart LR
    AE(["Agent d'enrôlement"])
    AC(["Agent de contrôle"])
    AN(["Analyste"])
    DE(["Décideur"])
    AU(["Auditeur"])
    CI(["Citoyen"])
    AD(["Super-admin"])

    subgraph Systeme["FANTARO 501"]
        U1["Importer le jeu de données"]
        U2["Enrôler personne / véhicule"]
        U3["Émettre / révoquer QR"]
        U4["Scanner et vérifier (hors ligne)"]
        U5["Enregistrer un contrôle / infraction"]
        U6["Synchroniser"]
        U7["Traiter doublons et anomalies"]
        U8["Consulter la carte de répartition"]
        U9["Simuler des scénarios de quotas"]
        U10["Valider un quota"]
        U11["Consulter prévisions et alertes"]
        U12["Interroger l'assistant IA"]
        U13["Vérifier l'intégrité du journal"]
        U14["Vérifier un véhicule (public)"]
        U15["Signaler un problème"]
        U16["Gérer utilisateurs, appareils, clés"]
    end
    AE --> U1 & U2 & U3
    AC --> U4 & U5 & U6
    AN --> U7 & U8 & U9 & U11 & U12
    DE --> U8 & U10 & U11 & U12
    AU --> U13
    CI --> U14 & U15
    AD --> U16
```

### 7.2 Diagramme de classes (modèle de domaine complet)

Légende : `*--` composition (la partie n'existe pas sans le tout), `o--` agrégation, `<|--` héritage, `-->` association orientée.

```mermaid
classDiagram
    direction LR

    class Utilisateur {
        +UUID id
        +String username
        +String email
        +Role role
        +String matricule
        +Bool totp_active
        +Bool actif
    }
    class Appareil {
        +UUID id
        +String libelle
        +Bytes cle_publique_ed25519
        +StatutAppareil statut
        +DateTime derniere_sync
    }

    class Zone {
        +UUID id
        +String code
        +String nom
        +TypeZone type
        +MultiPolygon geom
        +Int population
        +Int capacite_reference
    }

    class Personne {
        +UUID id
        +String nom
        +String prenoms
        +String nom_normalise
        +Date date_naissance
        +Sexe sexe
        +Bytes cin_chiffre
        +String cin_index_hmac
        +Bytes telephone_chiffre
        +String photo_url
        +Int score_completude
        +String source
    }
    class Organisation {
        +UUID id
        +String raison_sociale
        +TypeOrganisation type
        +String identifiant_fiscal
    }
    class ProfilConducteur {
        +UUID id
        +String code_public
        +StatutActeur statut
    }

    class Vehicule {
        +UUID id
        +String code_public
        +TypeVehicule type
        +String immatriculation
        +String immat_normalisee
        +String numero_cadre
        +String couleur
        +Int places
        +StatutActeur statut
        +Date date_enregistrement
    }
    class Propriete {
        +UUID id
        +Date date_debut
        +Date date_fin
    }
    class Affectation {
        +UUID id
        +TypeAffectation type
        +Date date_debut
        +Date date_fin
    }

    class CertificatCapacite {
        +UUID id
        +String numero
        +String categorie
        +Date date_delivrance
        +Date date_expiration
        +StatutDocument statut
        +estValide(date) Bool
    }
    class AutorisationExploitation {
        +UUID id
        +String numero
        +Date date_debut
        +Date date_fin
        +StatutDocument statut
        +estValide(date, zone) Bool
    }
    class PieceJustificative {
        +UUID id
        +TypePiece type
        +String fichier
        +String sha256
        +DateTime televerse_le
    }

    class CleSignature {
        +String kid
        +Bytes cle_publique
        +Bool active
        +DateTime cree_le
    }
    class CredentialQR {
        +UUID id
        +Int version
        +String jeton_ft1
        +DateTime emis_le
        +DateTime revoque_le
        +String motif_revocation
    }

    class Controle {
        +UUID id
        +DateTime horodatage_terrain
        +DateTime horodatage_reception
        +Point position
        +ResultatControle resultat
        +ModeControle mode
        +String version_regles
        +Bytes signature_appareil
    }
    class ConstatInfraction {
        +UUID id
        +String commentaire
        +String photo_url
    }
    class TypeInfraction {
        +String code
        +String libelle
        +Gravite gravite
    }
    class LotSynchronisation {
        +UUID id
        +DateTime recu_le
        +Int nb_elements
        +Int nb_rejetes
    }

    class CandidatDoublon {
        +UUID id
        +String entite_type
        +UUID id_a
        +UUID id_b
        +Float score
        +String methode
        +StatutRevue statut
    }
    class Anomalie {
        +UUID id
        +String code_regle
        +Gravite gravite
        +String entite_type
        +UUID entite_id
        +JSON details
        +StatutRevue statut
    }
    class SignalementCitoyen {
        +UUID id
        +String motif
        +Point position
        +DateTime cree_le
        +StatutRevue statut
    }

    class ScenarioSimulation {
        +UUID id
        +String titre
        +JSON parametres
        +JSON resultats
        +DateTime cree_le
    }
    class Quota {
        +UUID id
        +TypeVehicule type
        +Date periode_debut
        +Date periode_fin
        +Int valeur_recommandee
        +Int valeur_decidee
        +String justification
        +StatutQuota statut
    }
    class Prevision {
        +UUID id
        +TypeVehicule type
        +String modele
        +JSON serie
        +JSON intervalle
        +SuffisanceDonnees suffisance
        +Date saturation_estimee
    }

    class EvenementAudit {
        +BigInt seq
        +DateTime horodatage
        +String action
        +String entite_type
        +UUID entite_id
        +JSON diff
        +String hash_precedent
        +String hash
    }
    class SceauJournalier {
        +Date jour
        +BigInt seq_debut
        +BigInt seq_fin
        +String racine_merkle
        +Bytes signature
    }

    %% Identité et rôles
    Personne "1" *-- "0..1" ProfilConducteur : est conducteur
    Organisation "0..*" --> "1" Personne : représentant
    Personne "0..*" --> "0..1" Zone : réside dans

    %% Propriété et affectation (classes d'association historisées)
    Vehicule "1" *-- "1..*" Propriete : historique propriété
    Propriete "0..*" --> "0..1" Personne : titulaire personne
    Propriete "0..*" --> "0..1" Organisation : titulaire organisation
    Vehicule "1" *-- "0..*" Affectation
    Affectation "0..*" --> "1" ProfilConducteur

    %% Documents
    ProfilConducteur "1" *-- "0..*" CertificatCapacite
    Vehicule "1" *-- "0..*" AutorisationExploitation
    AutorisationExploitation "0..*" --> "1" Propriete : délivrée au titulaire
    AutorisationExploitation "0..*" --> "1" Zone : zone autorisée
    AutorisationExploitation "0..*" --> "0..1" Quota : imputée sur
    CertificatCapacite "1" o-- "0..*" PieceJustificative
    AutorisationExploitation "1" o-- "0..*" PieceJustificative

    %% QR
    Vehicule "0..1" --> "0..*" CredentialQR : versions véhicule
    ProfilConducteur "0..1" --> "0..*" CredentialQR : versions conducteur
    CredentialQR "0..*" --> "1" CleSignature : signé par

    %% Contrôle terrain
    Utilisateur "1" *-- "0..*" Appareil
    Controle "0..*" --> "1" Vehicule
    Controle "0..*" --> "0..1" ProfilConducteur
    Controle "0..*" --> "1" Utilisateur : agent
    Controle "0..*" --> "1" Appareil
    Controle "0..*" --> "0..1" Zone : localisé dans
    Controle "1" *-- "0..*" ConstatInfraction
    ConstatInfraction "0..*" --> "1" TypeInfraction
    LotSynchronisation "0..1" o-- "1..*" Controle
    Appareil "1" *-- "0..*" LotSynchronisation

    %% Qualité et signalements
    Anomalie "0..*" --> "0..1" Utilisateur : traitée par
    CandidatDoublon "0..*" --> "0..1" Utilisateur : décidé par
    SignalementCitoyen "0..*" --> "0..1" Vehicule

    %% Régulation
    Quota "0..*" --> "1" Zone
    Quota "0..*" --> "0..1" ScenarioSimulation : fondé sur
    Quota "0..*" --> "0..1" Utilisateur : décidé par
    ScenarioSimulation "0..*" --> "1" Utilisateur : auteur
    Prevision "0..*" --> "1" Zone
    Zone "0..1" o-- "0..*" Zone : parent / enfants

    %% Audit
    EvenementAudit "0..*" --> "0..1" Utilisateur : acteur
    SceauJournalier "1" o-- "1..*" EvenementAudit : scelle
```

#### Énumérations

```mermaid
classDiagram
    class Role { <<enumeration>> SUPERADMIN AGENT_ENROLEMENT AGENT_CONTROLE ANALYSTE DECIDEUR AUDITEUR }
    class TypeVehicule { <<enumeration>> CYCLO_POUSSE TUK_TUK }
    class StatutActeur { <<enumeration>> ACTIF SUSPENDU RADIE EN_ATTENTE }
    class StatutDocument { <<enumeration>> VALIDE EXPIRE SUSPENDU REVOQUE EN_INSTRUCTION }
    class ResultatControle { <<enumeration>> CONFORME A_REGULARISER NON_CONFORME }
    class ModeControle { <<enumeration>> EN_LIGNE HORS_LIGNE }
    class TypeZone { <<enumeration>> COMMUNE ARRONDISSEMENT FOKONTANY HEXAGONE_H3 }
    class TypeAffectation { <<enumeration>> PRINCIPAL RELAIS }
    class Gravite { <<enumeration>> INFO FAIBLE MOYENNE ELEVEE CRITIQUE }
    class StatutRevue { <<enumeration>> OUVERT CONFIRME REJETE RESOLU }
    class StatutQuota { <<enumeration>> RECOMMANDE PROPOSE DECIDE ARCHIVE }
    class SuffisanceDonnees { <<enumeration>> INSUFFISANTE PARTIELLE SUFFISANTE }
    class TypeOrganisation { <<enumeration>> COOPERATIVE ASSOCIATION SOCIETE }
```

#### Contraintes d'intégrité (invariants du domaine)

| #   | Invariant                                                                          | Mise en œuvre                                                     |
| --- | ---------------------------------------------------------------------------------- | ------------------------------------------------------------------ |
| I1  | Un véhicule enregistré a **exactement une** propriété ouverte (`date_fin IS NULL`) après chaque opération métier | Au plus une en base via contrainte unique partielle ; création/transfert atomique vérifiant qu'il en reste exactement une |
| I2  | Un conducteur a **au plus une** affectation `PRINCIPAL` ouverte            | Contrainte unique partielle                                        |
| I3  | Pas de chevauchement de périodes d'affectation pour un même couple               | `ExclusionConstraint` PostgreSQL (`daterange && `)             |
| I4  | Une `Propriete` a soit une Personne soit une Organisation (XOR)                  | `CheckConstraint`                                                |
| I5  | `date_expiration > date_delivrance`                                              | `CheckConstraint`                                                |
| I6  | Un `CredentialQR` concerne exactement un véhicule **ou** un conducteur ; un seul credential actif par sujet | `CheckConstraint` XOR sur les deux FK + une contrainte unique partielle par FK |
| I7  | `code_public` unique et chiffre de Damm valide                                   | `unique=True` + validateur                                       |
| I8  | `cin_index_hmac` unique pour une personne active                                 | Contrainte unique partielle                                        |
| I9  | Le nombre d'autorisations actives d'une zone ≤ `Quota.valeur_decidee`           | Vérifié dans la transaction de délivrance (verrou sur le quota) |
| I10 | `EvenementAudit` append-only, `seq` continu                                    | Trigger + verrou consultatif                                       |

### 7.3 Diagramme d'états — Autorisation d'exploitation

```mermaid
stateDiagram-v2
    [*] --> EN_INSTRUCTION : demande déposée
    EN_INSTRUCTION --> VALIDE : validée (quota disponible + certificat valide)
    EN_INSTRUCTION --> REJETEE : refus motivé
    VALIDE --> SUSPENDU : infraction grave / décision
    SUSPENDU --> VALIDE : levée de suspension
    VALIDE --> EXPIRE : date_fin dépassée (tâche nocturne)
    EXPIRE --> EN_INSTRUCTION : renouvellement
    VALIDE --> REVOQUE : retrait définitif
    SUSPENDU --> REVOQUE
    REJETEE --> [*]
    REVOQUE --> [*]
    note right of REVOQUE
        Révocation => QR révoqué
        + ajout liste de révocation
        + événement d'audit
    end note
```

### 7.4 Diagramme d'états — Contrôle hors ligne

```mermaid
stateDiagram-v2
    [*] --> SAISI_LOCAL : scan + saisie
    SAISI_LOCAL --> SIGNE : signature clé appareil
    SIGNE --> EN_FILE : stocké IndexedDB
    EN_FILE --> ENVOYE : réseau disponible
    ENVOYE --> ACCEPTE : signature OK + UUID nouveau
    ENVOYE --> DEJA_RECU : UUID déjà connu (idempotence)
    ENVOYE --> REJETE : signature invalide / appareil révoqué
    ENVOYE --> EN_FILE : erreur réseau (retry exponentiel)
    ACCEPTE --> [*]
    DEJA_RECU --> [*]
    REJETE --> [*]
```

### 7.5 Diagramme de séquence — Contrôle terrain sans réseau

```mermaid
sequenceDiagram
    autonumber
    actor Agent
    participant PWA as PWA Agent
    participant IDB as IndexedDB (chiffré)
    participant API as API Django
    participant DB as PostgreSQL

    Agent->>PWA: Scanne QR véhicule
    PWA->>PWA: Décode FT1 + vérifie signature Ed25519 (clé publique embarquée)
    PWA->>IDB: Cherche code dans liste de révocation + mini-registre
    IDB-->>PWA: Statuts, dates, photo conducteur
    Agent->>PWA: Scanne carte conducteur
    PWA->>PWA: Vérifie affectation + certificat + autorisation + zone
    PWA-->>Agent: 🟢 / 🟠 / 🔴 + motifs
    Agent->>PWA: Valide le contrôle (+ infractions, photo)
    PWA->>PWA: UUID v7 + GPS + signature appareil
    PWA->>IDB: Ajoute à la file de synchronisation
    Note over PWA,API: … plus tard, réseau retrouvé …
    PWA->>API: POST /sync/controles (lot)
    API->>API: Vérifie signatures + appareil actif
    API->>DB: BEGIN; INSERT ... ON CONFLICT (id) DO NOTHING; audit; COMMIT
    API-->>PWA: {acceptes, deja_recus, rejetes} + delta révocations + delta registre
    PWA->>IDB: Purge file, applique deltas
```

### 7.6 Diagramme de séquence — Enrôlement et émission du QR

```mermaid
sequenceDiagram
    autonumber
    actor AE as Agent d'enrôlement
    participant UI as Angular Back-office
    participant API as API Django
    participant DQ as Service Qualité
    participant DB as PostgreSQL
    participant SIG as Service Signature

    AE->>UI: Saisit personne + véhicule + documents
    UI->>API: POST /enrolements
    API->>DQ: Recherche doublons (CIN index, nom normalisé, plaque)
    DQ-->>API: Candidats (score)
    alt Doublon probable (score ≥ 85)
        API-->>UI: 409 + candidats → l'agent choisit : rattacher / créer quand même (justifié)
    else Pas de doublon
        API->>DB: BEGIN (atomic)
        API->>DB: INSERT Personne, ProfilConducteur, Vehicule, Propriete, Affectation
        API->>SIG: Signer payload FT1
        SIG-->>API: jeton signé
        API->>DB: INSERT CredentialQR + EvenementAudit (chaîné)
        API->>DB: COMMIT
        API-->>UI: 201 + code public + QR (PNG/PDF autocollant)
    end
```

### 7.7 Diagramme de séquence — Décision de quota

```mermaid
sequenceDiagram
    autonumber
    actor AN as Analyste
    actor DE as Décideur
    participant API as API
    participant ANA as Moteur d'analyse
    participant DB as PostgreSQL

    AN->>API: POST /scenarios (paramètres)
    API->>ANA: calculer_quota(zone, params)
    ANA-->>API: recommandation + sensibilité
    API->>DB: Sauver ScenarioSimulation + audit
    AN->>API: POST /quotas (propose, scenario_id)
    DE->>API: POST /quotas/{id}/decider (valeur, justification, code TOTP)
    API->>DB: BEGIN; SELECT quota FOR UPDATE; statut=DECIDE; audit; COMMIT
    API-->>DE: Décision enregistrée et scellée
```

### 7.8 Diagramme de composants / déploiement

```mermaid
flowchart TB
    subgraph Terrain
        T1["Smartphones Android agents<br/>PWA FANTARO"]
        T2["Smartphones passagers<br/>navigateur"]
    end
    subgraph Mairie["Salle serveur Mairie / hébergeur national"]
        N["Nginx (TLS, rate limit)"]
        G["Gunicorn + Django"]
        C["Celery worker + beat"]
        R["Redis"]
        PG[("PostgreSQL + PostGIS")]
        M[("MinIO")]
    end
    subgraph Secours
        B[("Sauvegarde chiffrée hors site<br/>quotidienne")]
    end
    T1 -- HTTPS 3G/4G --> N
    T2 -- HTTPS --> N
    N --> G --> PG
    G --> R --> C --> PG
    G --> M
    PG -. pg_dump chiffré .-> B
```

---

## 8. Atomicité : données et transactions

### 8.1 Atomicité des attributs (normalisation, 1FN → 3FN)

| Mauvaise pratique                            | Version atomique retenue                                                |
| -------------------------------------------- | ----------------------------------------------------------------------- |
| `nom_complet = "RAKOTO Jean Paul"`         | `nom`, `prenoms`, + `nom_normalise` (dérivé, pour la recherche) |
| `documents = "CC123;AE456"`                | Tables `CertificatCapacite`, `AutorisationExploitation`             |
| `conducteurs = "Jean, Paul"` sur Vehicule  | Table `Affectation` datée                                            |
| `adresse = "Lot II A 45 Tanambao"`         | `adresse_ligne` + FK `Zone` (fokontany)                             |
| `periode = "01/2026-12/2026"`              | `date_debut`, `date_fin` (types `date`)                           |
| `proprietaire_id` directement sur Vehicule | `Propriete` historisée (sinon on perd l'historique)                  |
| Statut calculé stocké sans source          | Statut stocké + recalcul nocturne + règle versionnée                 |

Les seuls champs JSON autorisés sont des **données non requêtées relationnellement** : `diff` d'audit, paramètres de scénario, séries de prévision.

### 8.2 Atomicité transactionnelle (ACID)

Règle d'or : **une opération métier = une transaction = un ou plusieurs événements d'audit dans la même transaction.** Si l'audit échoue, l'opération est annulée.

| Opération                 | Périmètre de la transaction                                                                                             | Verrous / garde-fous                                                        |
| -------------------------- | ------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------- |
| Enrôlement complet        | Personne + Profil + Véhicule + Propriété + Affectation + QR + Audit                                                    | `transaction.atomic()` ; contraintes uniques                              |
| Délivrance d'autorisation | Vérifier quota → créer autorisation → audit                                                                           | `SELECT ... FOR UPDATE` sur `Quota` (évite le dépassement concurrent) |
| Transfert de propriété   | Clôturer propriété N → ouvrir N+1 → révoquer QR → émettre QR v+1 → audit                                         | `FOR UPDATE` sur `Vehicule`                                             |
| Fusion de doublons         | Re-pointer toutes les FK de B vers A → B statut `RADIE` → audit avec mapping                                          | `FOR UPDATE` sur A et B (ordre par UUID pour éviter l'interblocage)      |
| Synchronisation d'un lot   | Par élément : `INSERT ... ON CONFLICT DO NOTHING` + audit ; un élément invalide n'annule pas les autres (savepoint) | Idempotence par UUID client                                                 |
| Décision de quota         | Statut → `DECIDE` + audit + 2FA vérifié                                                                              | `FOR UPDATE` sur le quota                                                 |
| Révocation                | Statut document + QR révoqué + entrée liste révocation + audit                                                        | Atomique                                                                    |
| Insertion audit            | Calcul hash basé sur le dernier hash                                                                                     | `pg_advisory_xact_lock(501)`                                              |
| Sceau journalier           | Lecture plage `seq` → Merkle → signature → insert                                                                    | Transaction `REPEATABLE READ`                                             |

**Idempotence API** : les endpoints d'écriture acceptent un en-tête `Idempotency-Key` ; la réponse est mémorisée 24 h dans Redis.

**Effets externes** (SMS, e-mails, PDF) : *pattern Outbox* → écrits dans une table `outbox` dans la transaction, envoyés par Celery après `COMMIT` (`transaction.on_commit`). Jamais de SMS envoyé pour une opération annulée.

---

## 9. Intelligence artificielle et analyse

> Le jury pèse l'IA à 20 %, mais évalue **ce qu'elle apporte**, pas la technologie. Chaque modèle ci-dessous répond à un besoin de la ville et est **explicable**.

### 9.1 Détection de doublons (Personnes)

1. **Normalisation** :
   - minuscules, suppression des accents et de la ponctuation ;
   - `y` en fin de mot → `i` (Rakotoniaina / Rakotoniainy) ;
   - tokens triés (ordre nom/prénoms variable) ;
   - téléphone au format `+261XXXXXXXXX` ; plaque sans espaces ni tirets.
2. **Blocage** : clé = année de naissance + 2 premières lettres du token le plus long.
3. **Score composite** (0–100) :
   `0.45 × sim_nom (token_set_ratio) + 0.25 × date_naissance_identique + 0.20 × téléphone_identique + 0.10 × même fokontany` ; **CIN identique → 100**.
4. **Seuils** : ≥ 85 doublon probable (revue prioritaire), 70–85 à vérifier, < 70 ignoré.
5. **Graphe** : composantes connexes sur (téléphone, CIN, adresse) via NetworkX → clusters suspects.

### 9.2 Moteur d'anomalies (règles explicables + ML)

| Code    | Règle                                                                                         | Gravité |
| ------- | ---------------------------------------------------------------------------------------------- | -------- |
| `A01` | Conducteur affecté à ≥ 2 véhicules actifs en même temps (type PRINCIPAL)                  | Élevée |
| `A02` | **Même véhicule contrôlé à 2 endroits distants de > 3 km en < 10 min** → QR cloné | Critique |
| `A03` | Autorisation active mais certificat du conducteur expiré                                      | Moyenne  |
| `A04` | Autorisation délivrée avant la date d'enregistrement du véhicule                            | Élevée |
| `A05` | Conducteur de moins de 18 ans à la date de délivrance du certificat                          | Critique |
| `A06` | Propriétaire avec un nombre anormal de véhicules (> p99 de la distribution)                  | Info     |
| `A07` | QR scanné après sa révocation                                                               | Critique |
| `A08` | Contrôle hors de la zone autorisée de façon répétée (≥ 3 fois / 30 j)                   | Moyenne  |
| `A09` | Même plaque normalisée sur 2 véhicules                                                      | Élevée |
| `A10` | Dates incohérentes (expiration < délivrance, futur lointain)                                 | Moyenne  |

**Couche ML** : *Isolation Forest* (scikit-learn) sur des caractéristiques agrégées par véhicule (nb contrôles, nb zones distinctes, taux non-conformité, dispersion horaire). Sortie : score + **3 variables les plus contributives** affichées à l'analyste.

### 9.3 Répartition (« les contrôles comme capteurs »)

- Chaque contrôle géolocalisé = une **observation** (véhicule V vu en position P à l'instant T).
- Estimation de la présence par zone : nombre de **véhicules distincts observés** sur 30 jours, pondéré par l'effort de contrôle (nb de contrôles réalisés dans la zone) pour éviter le biais « on voit plus là où on contrôle plus ».
- `présence_estimée(z) = véhicules_distincts(z) / taux_couverture(z)`, où `taux_couverture` est estimé par recapture (véhicules vus ≥ 2 fois) — méthode inspirée de **Lincoln-Petersen** (capture-recapture), utilisée en écologie pour estimer une population qu'on ne peut pas compter entièrement. **Idée très originale à mettre en avant.**

  `N̂ = (n1 × n2) / m` : `n1` véhicules vus en semaine 1, `n2` en semaine 2, `m` vus les deux semaines → estimation du **parc réellement en circulation, y compris les véhicules non enregistrés** (en comparant avec le registre).

### 9.4 Quota recommandé (modèle offre/demande transparent)

Pour une zone `z` et un type `t` :

```
Demande_courses/jour   = Population(z) × Déplacements_motorisés/hab/jour × Part_modale(t)
Capacité_véhicule/jour = Courses/véhicule/jour(t)
Besoin_véhicules       = Demande / Capacité × (1 + Marge_pointe)
Plafond_viabilité      = Revenu_total_zone / Revenu_minimal_viable_par_véhicule
Quota_recommandé       = min(Besoin_véhicules, Plafond_viabilité)
Indice_saturation      = Parc_actuel / Quota_recommandé
```

- **Tous les paramètres sont des curseurs** avec valeurs par défaut documentées et marquées « hypothèse à calibrer par enquête ».
- **Analyse de sensibilité** : graphique « quel paramètre fait le plus varier le quota » (tornado chart).
- Indice de saturation : < 0,8 sous-dotée · 0,8–1,0 équilibrée · 1,0–1,2 tendue · > 1,2 saturée.

### 9.5 Prévision et anticipation

- Série : nombre de véhicules actifs / mois (dérivée des dates d'enregistrement et de radiation).
- Sélection automatique du modèle selon le **niveau de suffisance** (voir F8).
- Statsmodels `ExponentialSmoothing` (Holt / Holt-Winters) ; intervalle à 80 % et 95 %.
- **Date de saturation** = premier mois où la borne centrale dépasse le quota décidé ; affichage aussi de la borne basse/haute (« entre mars et août 2027 »).
- **Back-test** affiché (erreur MAPE sur les 3 derniers mois) → honnêteté vis-à-vis du jury.

### 9.6 Assistant décisionnel (LLM encadré)

```
Question utilisateur ─► LLM (function calling) ─► choisit 1 fonction whitelistée + paramètres validés (Pydantic)
                                               ─► exécution Django ORM (lecture seule, permissions du rôle)
                                               ─► réponse rédigée + chiffres + date des données
```

Fonctions exposées : `compter_vehicules`, `taux_conformite`, `top_zones_saturees`, `documents_expirant`, `resume_anomalies`, `prevision_zone`. Le LLM **ne voit jamais de données personnelles** (agrégats uniquement).

---

## 10. Sécurité et protection des données

### 10.1 Mesures

| Domaine            | Mesure                                                                                                                                                                                                                   |
| ------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Authentification   | Mots de passe Argon2 ; **TOTP 2FA obligatoire** pour DECIDEUR, ANALYSTE, SUPERADMIN, AUDITEUR ; verrouillage après échecs (`django-axes`)                                                                      |
| Sessions           | JWT courte durée (15 min) + refresh rotatif en cookie `HttpOnly`, `Secure`, `SameSite=Strict`                                                                                                                     |
| Autorisations      | RBAC + **filtrage par zone** (un agent ne voit que sa zone hors ligne)                                                                                                                                             |
| Données sensibles | CIN et téléphone **chiffrés au repos** (Fernet/AES) ; **index aveugle HMAC** pour l'unicité/recherche exacte                                                                                             |
| Minimisation       | Page publique sans nom ni CIN ; analytique sur vues pseudonymisées ; LLM sur agrégats                                                                                                                                  |
| Hors ligne         | IndexedDB chiffrée (clé dérivée du PIN agent via PBKDF2) ; effacement à distance d'un appareil révoqué                                                                                                            |
| Transport          | TLS 1.2+ ; HSTS ; CSP stricte côté Angular                                                                                                                                                                             |
| API                | Limitation de débit (DRF throttling + Nginx), validation stricte des entrées (serializers)                                                                                                                             |
| Intégrité        | QR signés, contrôles signés, audit chaîné et scellé                                                                                                                                                                |
| Fichiers           | SHA-256 de chaque pièce justificative stocké ; antivirus (ClamAV) en option                                                                                                                                            |
| Sauvegardes        | `pg_dump` quotidien chiffré, rétention 30 j, test de restauration                                                                                                                                                    |
| Conformité        | Démarche alignée sur la loi malgache relative à la protection des données à caractère personnel (loi n° 2014-038, à confirmer avec le juriste de la commune) : finalité, durée de conservation, droit d'accès |

### 10.2 Fiabilité des données

- Pipeline d'ingestion avec rapport.
- Contraintes en base (pas seulement dans le code).
- File de revue humaine pour toute fusion ou correction automatique.
- Indice de santé du registre affiché en permanence.
- Règles versionnées.

---

## 11. Stack technique détaillée

### Backend — Django

| Besoin             | Choix                                                                              |
| ------------------ | ---------------------------------------------------------------------------------- |
| Framework          | **Django 5.x** + **Django REST Framework**                             |
| Base de données   | **PostgreSQL 16 + PostGIS** (`django.contrib.gis`)                         |
| Auth               | `djangorestframework-simplejwt`, `django-otp` (TOTP), `django-axes`          |
| Filtres / docs API | `django-filter`, `drf-spectacular` (OpenAPI/Swagger)                           |
| Tâches            | **Celery** + **Redis** (+ `django-celery-beat`)                      |
| Crypto             | **PyNaCl** (Ed25519), `cryptography` (Fernet), `hashlib`                 |
| Données / IA      | `pandas`, `rapidfuzz`, `scikit-learn`, `statsmodels`, `networkx`, `h3` |
| QR / PDF           | `segno` (QR), **WeasyPrint** (PDF)                                         |
| Import             | `django-import-export` ou pipeline pandas maison                                 |
| LLM (optionnel)    | SDK du fournisseur choisi avec *function calling*                                |
| Tests              | `pytest-django`, `factory_boy`                                                 |

### Frontend — Angular

| Besoin            | Choix                                                                     |
| ----------------- | ------------------------------------------------------------------------- |
| Framework         | **Angular 18/19**, composants *standalone*, **Signals**     |
| UI                | **Angular Material** (ou PrimeNG) + thème aux couleurs de Tamatave |
| PWA / hors ligne  | `@angular/pwa` (service worker), **Dexie.js** (IndexedDB)         |
| Scan QR           | `@zxing/ngx-scanner`                                                    |
| Crypto navigateur | `libsodium-wrappers` (vérification Ed25519, signature appareil)        |
| Cartes            | **MapLibre GL** ou `@bluehalo/ngx-leaflet` + `h3-js`            |
| Graphiques        | **ngx-echarts** (ECharts)                                           |
| Formulaires       | Reactive Forms typés                                                     |
| État             | Signals + services (pas besoin de NgRx en 48 h)                           |
| i18n              | Français + malgache (`@angular/localize` ou `ngx-translate`)         |

### DevOps

- **Docker Compose** : `db`, `redis`, `api`, `worker`, `beat`, `web`, `nginx`.
- Données de démo : commande `python manage.py seed_demo`.
- CI minimale : lint + tests (GitHub Actions).

---

## 12. Arborescence du projet

```
fantaro501/
├── docker-compose.yml
├── .env.example
├── backend/
│   ├── manage.py
│   ├── config/                 # settings (base/dev/prod), urls, celery.py
│   └── apps/
│       ├── core/               # utilisateurs, rôles, appareils, zones, utilitaires (damm, normalisation)
│       ├── registre/           # Personne, Organisation, ProfilConducteur, Vehicule, Propriete, Affectation
│       ├── documents/          # CertificatCapacite, AutorisationExploitation, PieceJustificative, règles
│       ├── identite/           # CleSignature, CredentialQR, signature FT1, liste de révocation
│       ├── controle/           # Controle, ConstatInfraction, TypeInfraction, LotSynchronisation, sync
│       ├── qualite/            # ingestion, doublons, anomalies, santé du registre
│       ├── analyse/            # répartition, capture-recapture, quotas, scénarios, prévisions
│       ├── audit/              # EvenementAudit, SceauJournalier, vérification
│       ├── citoyen/            # vérification publique, signalements
│       ├── assistant/          # fonctions whitelistées + LLM
│       └── rapports/           # PDF, exports, outbox
└── frontend/
    └── src/app/
        ├── core/               # auth, interceptors, guards, api client
        ├── shared/             # composants UI, pipes (statut, dates)
        ├── features/
        │   ├── tableau-de-bord/
        │   ├── registre/       # liste, fiche 360°, enrôlement (stepper)
        │   ├── qualite/        # doublons, anomalies, ingestion
        │   ├── carte/
        │   ├── regulation/     # simulateur, quotas, prévisions
        │   ├── audit/
        │   └── assistant/
        ├── agent/              # PWA : scan, résultat, file de sync, paramètres
        └── public/             # page de vérification citoyenne
```

---

## 13. Code clé prêt à l'emploi

### 13.1 Chiffre de contrôle Damm (`apps/core/damm.py`)

```python
_DAMM = (
    (0, 3, 1, 7, 5, 9, 8, 6, 4, 2), (7, 0, 9, 2, 1, 5, 4, 8, 6, 3),
    (4, 2, 0, 6, 8, 7, 1, 3, 5, 9), (1, 7, 5, 0, 9, 8, 3, 4, 2, 6),
    (6, 1, 2, 3, 0, 4, 5, 9, 7, 8), (3, 6, 7, 4, 2, 0, 9, 5, 8, 1),
    (5, 8, 6, 9, 7, 2, 0, 1, 3, 4), (8, 9, 4, 5, 3, 6, 2, 0, 1, 7),
    (9, 4, 3, 8, 6, 1, 7, 2, 0, 5), (2, 5, 8, 1, 4, 3, 6, 7, 9, 0),
)

def damm_digit(number: str) -> int:
    interim = 0
    for ch in number:
        interim = _DAMM[interim][int(ch)]
    return interim

def make_code(type_code: str, seq: int) -> str:
    num = f"{seq:04d}"
    return f"501-{type_code}-{num}-{damm_digit(num)}"

def is_valid_code(code: str) -> bool:
    try:
        _, _, num, check = code.split("-")
        return damm_digit(num + check) == 0
    except ValueError:
        return False
```

### 13.2 Modèles essentiels (`apps/registre/models.py`, extrait)

```python
import uuid
from django.contrib.gis.db import models
from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import DateRangeField, RangeOperators
from django.db.models import Q, F, CheckConstraint, UniqueConstraint


class TypeVehicule(models.TextChoices):
    CYCLO_POUSSE = "CP", "Cyclo-pousse"
    TUK_TUK = "TK", "Tuk-tuk"


class StatutActeur(models.TextChoices):
    ACTIF = "ACTIF"; SUSPENDU = "SUSPENDU"; RADIE = "RADIE"; EN_ATTENTE = "EN_ATTENTE"


class Personne(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    nom = models.CharField(max_length=120)
    prenoms = models.CharField(max_length=200, blank=True)
    nom_normalise = models.CharField(max_length=320, db_index=True)
    date_naissance = models.DateField(null=True)
    cin_chiffre = models.BinaryField(null=True)
    cin_index_hmac = models.CharField(max_length=64, null=True, blank=True)
    telephone_chiffre = models.BinaryField(null=True)
    zone = models.ForeignKey("core.Zone", null=True, on_delete=models.PROTECT)
    statut = models.CharField(max_length=12, choices=StatutActeur.choices, default=StatutActeur.ACTIF)
    source = models.CharField(max_length=40, default="SAISIE")
    cree_le = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            UniqueConstraint(fields=["cin_index_hmac"],
                             condition=Q(statut="ACTIF") & Q(cin_index_hmac__isnull=False),
                             name="uniq_cin_actif"),
        ]


class Organisation(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    raison_sociale = models.CharField(max_length=200)
    type = models.CharField(max_length=20)
    representant = models.ForeignKey(Personne, on_delete=models.PROTECT)


class ProfilConducteur(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    personne = models.OneToOneField(Personne, on_delete=models.PROTECT, related_name="profil_conducteur")
    code_public = models.CharField(max_length=20, unique=True)
    statut = models.CharField(max_length=12, choices=StatutActeur.choices, default=StatutActeur.ACTIF)


class Vehicule(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code_public = models.CharField(max_length=20, unique=True)
    type = models.CharField(max_length=2, choices=TypeVehicule.choices)
    immatriculation = models.CharField(max_length=30, blank=True)
    immat_normalisee = models.CharField(max_length=30, db_index=True, blank=True)
    numero_cadre = models.CharField(max_length=60, blank=True)
    couleur = models.CharField(max_length=30, blank=True)
    places = models.PositiveSmallIntegerField(default=2)
    statut = models.CharField(max_length=12, choices=StatutActeur.choices, default=StatutActeur.ACTIF)
    date_enregistrement = models.DateField()


class Propriete(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    vehicule = models.ForeignKey(Vehicule, on_delete=models.PROTECT, related_name="proprietes")
    personne = models.ForeignKey(Personne, null=True, blank=True, on_delete=models.PROTECT)
    organisation = models.ForeignKey(Organisation, null=True, blank=True, on_delete=models.PROTECT)
    date_debut = models.DateField()
    date_fin = models.DateField(null=True, blank=True)

    class Meta:
        constraints = [
            CheckConstraint(  # XOR personne / organisation
                check=(Q(personne__isnull=False) & Q(organisation__isnull=True))
                | (Q(personne__isnull=True) & Q(organisation__isnull=False)),
                name="propriete_titulaire_xor"),
            UniqueConstraint(fields=["vehicule"], condition=Q(date_fin__isnull=True),
                             name="une_propriete_ouverte_par_vehicule"),
            CheckConstraint(check=Q(date_fin__isnull=True) | Q(date_fin__gte=F("date_debut")),
                            name="propriete_dates_coherentes"),
        ]


class Affectation(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    vehicule = models.ForeignKey(Vehicule, on_delete=models.PROTECT, related_name="affectations")
    conducteur = models.ForeignKey(ProfilConducteur, on_delete=models.PROTECT, related_name="affectations")
    type = models.CharField(max_length=10, default="PRINCIPAL")
    periode = DateRangeField()  # [debut, fin)

    class Meta:
        constraints = [
            ExclusionConstraint(  # pas de chevauchement pour un même conducteur en PRINCIPAL
                name="no_overlap_conducteur_principal",
                expressions=[("conducteur", RangeOperators.EQUAL),
                             ("periode", RangeOperators.OVERLAPS)],
                condition=Q(type="PRINCIPAL"),
            ),
        ]
```

Chaque `CredentialQR` est rattaché à un seul sujet : un véhicule ou un profil conducteur. Les deux clés étrangères sont nullables individuellement, mais une contrainte XOR impose qu'une seule soit renseignée. Les contraintes uniques partielles empêchent plusieurs QR actifs pour un même sujet tout en conservant l'historique des versions révoquées.

```python
class CredentialQR(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    vehicule = models.ForeignKey(
        Vehicule, null=True, blank=True, on_delete=models.PROTECT, related_name="credentials_qr"
    )
    conducteur = models.ForeignKey(
        ProfilConducteur, null=True, blank=True, on_delete=models.PROTECT, related_name="credentials_qr"
    )
    cle_signature = models.ForeignKey("identite.CleSignature", on_delete=models.PROTECT)
    version = models.PositiveIntegerField()
    jeton_ft1 = models.TextField()
    emis_le = models.DateTimeField()
    revoque_le = models.DateTimeField(null=True, blank=True)
    motif_revocation = models.CharField(max_length=200, blank=True)

    class Meta:
        constraints = [
            CheckConstraint(
                check=(Q(vehicule__isnull=False) & Q(conducteur__isnull=True))
                | (Q(vehicule__isnull=True) & Q(conducteur__isnull=False)),
                name="credential_qr_sujet_xor",
            ),
            UniqueConstraint(
                fields=["vehicule"],
                condition=Q(vehicule__isnull=False) & Q(revoque_le__isnull=True),
                name="credential_qr_vehicule_actif_unique",
            ),
            UniqueConstraint(
                fields=["conducteur"],
                condition=Q(conducteur__isnull=False) & Q(revoque_le__isnull=True),
                name="credential_qr_conducteur_actif_unique",
            ),
        ]
```

> `ExclusionConstraint` sur un UUID nécessite l'extension `btree_gist` : ajouter `BtreeGistExtension()` dans une migration.

### 13.3 Journal d'audit chaîné (`apps/audit/`)

```python
# models.py
import hashlib, json
from django.db import models


class EvenementAudit(models.Model):
    seq = models.BigAutoField(primary_key=True)
    horodatage = models.DateTimeField(auto_now_add=True)
    acteur = models.ForeignKey("core.Utilisateur", null=True, on_delete=models.PROTECT)
    action = models.CharField(max_length=60)
    entite_type = models.CharField(max_length=60)
    entite_id = models.CharField(max_length=64)
    diff = models.JSONField(default=dict)
    hash_precedent = models.CharField(max_length=64)
    hash = models.CharField(max_length=64, unique=True)

    class Meta:
        ordering = ["seq"]


def canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def compute_hash(prev: str, horodatage, acteur_id, action, entite_type, entite_id, diff) -> str:
    body = canonical({"p": prev, "t": horodatage.isoformat(), "a": str(acteur_id),
                      "x": action, "et": entite_type, "ei": str(entite_id),
                      "d": hashlib.sha256(canonical(diff).encode()).hexdigest()})
    return hashlib.sha256(body.encode()).hexdigest()
```

```python
# services.py
from django.db import connection, transaction
from django.utils import timezone
from .models import EvenementAudit, compute_hash

GENESIS = "0" * 64
AUDIT_LOCK_KEY = 501


def journaliser(acteur, action: str, entite, diff: dict) -> EvenementAudit:
    """À appeler DANS la transaction de l'opération métier."""
    assert connection.in_atomic_block, "journaliser() doit être appelé dans transaction.atomic()"
    with connection.cursor() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(%s)", [AUDIT_LOCK_KEY])
    dernier = EvenementAudit.objects.order_by("-seq").only("hash").first()
    prev = dernier.hash if dernier else GENESIS
    now = timezone.now()
    h = compute_hash(prev, now, getattr(acteur, "id", None), action,
                     entite.__class__.__name__, entite.pk, diff)
    evt = EvenementAudit(acteur=acteur, action=action, entite_type=entite.__class__.__name__,
                         entite_id=str(entite.pk), diff=diff, hash_precedent=prev, hash=h)
    evt.horodatage = now
    evt.save(force_insert=True)
    return evt


def verifier_chaine():
    prev = GENESIS
    for e in EvenementAudit.objects.order_by("seq").iterator(chunk_size=2000):
        attendu = compute_hash(prev, e.horodatage, e.acteur_id, e.action, e.entite_type, e.entite_id, e.diff)
        if e.hash_precedent != prev or e.hash != attendu:
            return {"integre": False, "premier_maillon_corrompu": e.seq}
        prev = e.hash
    return {"integre": True, "dernier_hash": prev}
```

> Avec `auto_now_add`, Django écrase `horodatage` au `save()` : retirer `auto_now_add` et passer `horodatage = models.DateTimeField()` pour que la valeur hachée soit exactement celle stockée.

Migration SQL pour rendre la table append-only :

```python
# apps/audit/migrations/0002_append_only.py
from django.db import migrations

SQL = """
CREATE OR REPLACE FUNCTION audit_interdit_modif() RETURNS trigger AS $$
BEGIN RAISE EXCEPTION 'Journal d''audit en ajout seul : % interdit', TG_OP; END;
$$ LANGUAGE plpgsql;
CREATE TRIGGER audit_no_update BEFORE UPDATE OR DELETE ON audit_evenementaudit
FOR EACH ROW EXECUTE FUNCTION audit_interdit_modif();
"""

class Migration(migrations.Migration):
    dependencies = [("audit", "0001_initial")]
    operations = [migrations.RunSQL(SQL, reverse_sql="DROP TRIGGER IF EXISTS audit_no_update ON audit_evenementaudit;")]
```

Sceau de Merkle quotidien :

```python
# apps/audit/tasks.py
import hashlib
from celery import shared_task
from django.db import transaction
from django.utils import timezone
from .models import EvenementAudit, SceauJournalier
from apps.identite.signature import signer_bytes


def merkle_root(hashes: list[str]) -> str:
    level = [bytes.fromhex(h) for h in hashes] or [b"\x00" * 32]
    while len(level) > 1:
        if len(level) % 2:
            level.append(level[-1])
        level = [hashlib.sha256(level[i] + level[i + 1]).digest() for i in range(0, len(level), 2)]
    return level[0].hex()


@shared_task
def sceller_journee(jour_iso: str | None = None):
    jour = timezone.localdate() - timezone.timedelta(days=1) if not jour_iso else timezone.datetime.fromisoformat(jour_iso).date()
    with transaction.atomic():
        evts = list(EvenementAudit.objects.filter(horodatage__date=jour).order_by("seq").values_list("seq", "hash"))
        if not evts:
            return
        racine = merkle_root([h for _, h in evts])
        SceauJournalier.objects.create(jour=jour, seq_debut=evts[0][0], seq_fin=evts[-1][0],
                                       racine_merkle=racine, signature=signer_bytes(racine.encode()))
```

### 13.4 Signature des QR FT1 (`apps/identite/signature.py`)

```python
import base64, json
from django.conf import settings
from nacl.signing import SigningKey, VerifyKey
from nacl.exceptions import BadSignatureError

_SK = SigningKey(bytes.fromhex(settings.FT1_SIGNING_KEY_HEX))  # à charger depuis un secret, jamais en clair dans le dépôt
KID = settings.FT1_KID


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def signer_bytes(data: bytes) -> bytes:
    return _SK.sign(data).signature


def emettre_ft1(payload: dict) -> str:
    payload = {"k": KID, **payload}
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return f"FT1.{_b64(raw)}.{_b64(signer_bytes(raw))}"


def verifier_ft1(token: str, cles_publiques: dict[str, bytes]) -> dict | None:
    try:
        prefix, p, s = token.split(".")
        if prefix != "FT1":
            return None
        raw = _unb64(p)
        payload = json.loads(raw)
        VerifyKey(cles_publiques[payload["k"]]).verify(raw, _unb64(s))
        return payload
    except (ValueError, KeyError, BadSignatureError):
        return None
```

Génération de la clé (une fois) :

```bash
python -c "from nacl.signing import SigningKey; k=SigningKey.generate(); print('PRIV', k.encode().hex()); print('PUB', k.verify_key.encode().hex())"
```

### 13.5 Vérification hors ligne côté Angular (`agent/services/ft1-verifier.service.ts`)

```typescript
import { Injectable } from '@angular/core';
import sodium from 'libsodium-wrappers';

export interface Ft1Payload {
  k: string; c: string; t: 'CP' | 'TK' | 'CD'; p: string;
  ae?: string; z?: string; v: number; i: number;
}

export type Verdict =
  | { ok: true; payload: Ft1Payload }
  | { ok: false; raison: 'FORMAT' | 'SIGNATURE' | 'CLE_INCONNUE' };

@Injectable({ providedIn: 'root' })
export class Ft1VerifierService {
  private ready = sodium.ready;
  /** kid -> clé publique hex, embarquée dans le build + mise à jour à la sync */
  private keys: Record<string, string> = {};

  setKeys(keys: Record<string, string>) { this.keys = keys; }

  private b64urlToBytes(s: string): Uint8Array {
    return sodium.from_base64(s, sodium.base64_variants.URLSAFE_NO_PADDING);
  }

  async verify(token: string): Promise<Verdict> {
    await this.ready;
    const parts = token.split('.');
    if (parts.length !== 3 || parts[0] !== 'FT1') return { ok: false, raison: 'FORMAT' };
    const raw = this.b64urlToBytes(parts[1]);
    const sig = this.b64urlToBytes(parts[2]);
    let payload: Ft1Payload;
    try { payload = JSON.parse(new TextDecoder().decode(raw)); }
    catch { return { ok: false, raison: 'FORMAT' }; }
    const pubHex = this.keys[payload.k];
    if (!pubHex) return { ok: false, raison: 'CLE_INCONNUE' };
    const valid = sodium.crypto_sign_verify_detached(sig, raw, sodium.from_hex(pubHex));
    return valid ? { ok: true, payload } : { ok: false, raison: 'SIGNATURE' };
  }
}
```

### 13.6 File de synchronisation hors ligne (Dexie)

```typescript
// agent/data/agent-db.ts
import Dexie, { Table } from 'dexie';

export interface ControleLocal {
  id: string;                 // UUID v7 généré sur l'appareil
  vehiculeCode: string;
  conducteurCode?: string;
  horodatage: string;         // ISO
  lat?: number; lng?: number;
  resultat: 'CONFORME' | 'A_REGULARISER' | 'NON_CONFORME';
  infractions: string[];
  signature: string;          // base64 Ed25519 (clé appareil)
  etat: 'EN_FILE' | 'ENVOYE';
}

export interface VehiculeCache { code: string; statut: string; aeFin?: string; zone?: string; conducteurs: string[]; }
export interface Revocation { code: string; version: number; }

export class AgentDb extends Dexie {
  controles!: Table<ControleLocal, string>;
  vehicules!: Table<VehiculeCache, string>;
  revocations!: Table<Revocation, string>;
  meta!: Table<{ key: string; value: string }, string>;

  constructor() {
    super('fantaro501-agent');
    this.version(1).stores({
      controles: 'id, etat, horodatage',
      vehicules: 'code, zone',
      revocations: 'code',
      meta: 'key',
    });
  }
}
export const agentDb = new AgentDb();
```

```typescript
// agent/services/sync.service.ts
import { Injectable, inject, signal } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { firstValueFrom } from 'rxjs';
import { agentDb } from '../data/agent-db';

@Injectable({ providedIn: 'root' })
export class SyncService {
  private http = inject(HttpClient);
  enAttente = signal(0);
  derniereSync = signal<string | null>(null);

  constructor() {
    window.addEventListener('online', () => this.synchroniser());
    setInterval(() => navigator.onLine && this.synchroniser(), 60_000);
  }

  async synchroniser(): Promise<void> {
    const lot = await agentDb.controles.where('etat').equals('EN_FILE').limit(200).toArray();
    const curseur = (await agentDb.meta.get('curseur'))?.value ?? null;
    try {
      const res: any = await firstValueFrom(this.http.post('/api/v1/sync/', { controles: lot, curseur }));
      const ok = [...res.acceptes, ...res.deja_recus];
      await agentDb.transaction('rw', agentDb.controles, agentDb.vehicules, agentDb.revocations, agentDb.meta, async () => {
        await agentDb.controles.bulkDelete(ok);
        await agentDb.vehicules.bulkPut(res.delta_vehicules);
        await agentDb.revocations.bulkPut(res.delta_revocations);
        await agentDb.meta.put({ key: 'curseur', value: res.nouveau_curseur });
      });
      this.derniereSync.set(new Date().toISOString());
    } catch {
      /* hors ligne : on réessaiera */
    } finally {
      this.enAttente.set(await agentDb.controles.where('etat').equals('EN_FILE').count());
    }
  }
}
```

### 13.7 Endpoint de synchronisation idempotent (Django)

```python
# apps/controle/views.py
from django.db import transaction, IntegrityError
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from apps.core.permissions import EstAgentControleAvecAppareil
from apps.audit.services import journaliser
from .models import Controle
from .serializers import ControleSyncSerializer
from .crypto import verifier_signature_appareil
from .deltas import construire_deltas


@api_view(["POST"])
@permission_classes([EstAgentControleAvecAppareil])
def synchroniser(request):
    appareil = request.appareil
    acceptes, deja, rejetes = [], [], []
    for item in request.data.get("controles", []):
        ser = ControleSyncSerializer(data=item)
        if not ser.is_valid() or not verifier_signature_appareil(appareil, item):
            rejetes.append({"id": item.get("id"), "raison": "INVALIDE"})
            continue
        try:
            with transaction.atomic():  # savepoint par élément
                ctrl, cree = Controle.objects.get_or_create(
                    id=ser.validated_data["id"],
                    defaults={**ser.validated_data, "agent": request.user, "appareil": appareil},
                )
                if cree:
                    journaliser(request.user, "CONTROLE_SYNC", ctrl, {"resultat": ctrl.resultat})
                (acceptes if cree else deja).append(str(ctrl.id))
        except IntegrityError:
            rejetes.append({"id": item.get("id"), "raison": "CONFLIT"})
    deltas = construire_deltas(request.user, request.data.get("curseur"))
    return Response({"acceptes": acceptes, "deja_recus": deja, "rejetes": rejetes, **deltas})
```

### 13.8 Normalisation et doublons (`apps/qualite/doublons.py`)

```python
import re, unicodedata
from collections import defaultdict
from rapidfuzz import fuzz


def normaliser_nom(nom: str, prenoms: str = "") -> str:
    s = unicodedata.normalize("NFKD", f"{nom} {prenoms}").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z ]", " ", s)
    tokens = [re.sub(r"y$", "i", t) for t in s.split() if t]
    return " ".join(sorted(tokens))


def cle_blocage(p) -> str:
    tokens = p["nom_normalise"].split()
    plus_long = max(tokens, key=len) if tokens else ""
    annee = p["date_naissance"].year if p.get("date_naissance") else 0
    return f"{annee}-{plus_long[:2]}"


def score(a, b) -> float:
    if a.get("cin_index_hmac") and a["cin_index_hmac"] == b.get("cin_index_hmac"):
        return 100.0
    s = 0.45 * fuzz.token_set_ratio(a["nom_normalise"], b["nom_normalise"])
    s += 25 if a.get("date_naissance") and a["date_naissance"] == b.get("date_naissance") else 0
    s += 20 if a.get("tel_index") and a["tel_index"] == b.get("tel_index") else 0
    s += 10 if a.get("zone_id") and a["zone_id"] == b.get("zone_id") else 0
    return round(s, 1)


def detecter(personnes: list[dict], seuil: float = 70) -> list[tuple]:
    blocs = defaultdict(list)
    for p in personnes:
        blocs[cle_blocage(p)].append(p)
    candidats = []
    for groupe in blocs.values():
        for i in range(len(groupe)):
            for j in range(i + 1, len(groupe)):
                sc = score(groupe[i], groupe[j])
                if sc >= seuil:
                    candidats.append((groupe[i]["id"], groupe[j]["id"], sc))
    return sorted(candidats, key=lambda c: -c[2])
```

### 13.9 Quota et capture-recapture (`apps/analyse/`)

```python
from dataclasses import dataclass


@dataclass
class ParamsQuota:
    population: int
    deplacements_par_hab: float = 1.2      # hypothèse à calibrer
    part_modale: float = 0.25              # part des déplacements faits avec ce type
    courses_par_vehicule: float = 25
    marge_pointe: float = 0.15
    revenu_moyen_course: float = 1000      # Ariary, hypothèse
    revenu_min_viable_jour: float = 20000  # Ariary, hypothèse


def quota_recommande(p: ParamsQuota, parc_actuel: int) -> dict:
    demande = p.population * p.deplacements_par_hab * p.part_modale
    besoin = demande / p.courses_par_vehicule * (1 + p.marge_pointe)
    plafond = (demande * p.revenu_moyen_course) / p.revenu_min_viable_jour
    quota = int(min(besoin, plafond))
    sat = parc_actuel / quota if quota else None
    niveau = ("SOUS_DOTEE" if sat < 0.8 else "EQUILIBREE" if sat <= 1.0
              else "TENDUE" if sat <= 1.2 else "SATUREE") if sat is not None else "INCONNU"
    return {"demande_courses_jour": round(demande), "besoin": round(besoin),
            "plafond_viabilite": round(plafond), "quota_recommande": quota,
            "indice_saturation": round(sat, 2) if sat else None, "niveau": niveau}


def lincoln_petersen(vus_periode_1: set, vus_periode_2: set) -> dict:
    """Estime le parc réellement en circulation à partir de deux vagues de contrôles."""
    n1, n2, m = len(vus_periode_1), len(vus_periode_2), len(vus_periode_1 & vus_periode_2)
    if m == 0:
        return {"estimation": None, "fiable": False}
    n_chapman = (n1 + 1) * (n2 + 1) / (m + 1) - 1  # estimateur de Chapman (moins biaisé)
    return {"estimation": round(n_chapman), "n1": n1, "n2": n2, "recaptures": m, "fiable": m >= 7}
```

---

## 14. API REST — endpoints

| Méthode | Endpoint                                          | Rôle                     | Description                       |
| -------- | ------------------------------------------------- | ------------------------- | --------------------------------- |
| POST     | `/api/v1/auth/login/`                           | tous                      | JWT (+ TOTP si requis)            |
| POST     | `/api/v1/import/`                               | AGENT_ENROLEMENT          | Import jeu de données → rapport |
| GET/POST | `/api/v1/personnes/`                            | ENROL, ANALYSTE           | Liste / création                 |
| GET/POST | `/api/v1/vehicules/`                            | ENROL, ANALYSTE           | Liste / création                 |
| GET      | `/api/v1/vehicules/{id}/fiche360/`              | ENROL, ANALYSTE, CONTROLE | Fiche complète + chronologie     |
| POST     | `/api/v1/enrolements/`                          | ENROL                     | Enrôlement atomique complet      |
| POST     | `/api/v1/vehicules/{id}/transfert/`             | ENROL                     | Transfert de propriété          |
| POST     | `/api/v1/autorisations/`                        | ENROL                     | Délivrance (vérifie quota)      |
| POST     | `/api/v1/qr/{id}/revoquer/`                     | ENROL, SUPERADMIN         | Révocation                       |
| GET      | `/api/v1/qr/{id}/autocollant.pdf`               | ENROL                     | Autocollant imprimable            |
| POST     | `/api/v1/controles/verifier/`                   | CONTROLE                  | Vérification en ligne            |
| POST     | `/api/v1/sync/`                                 | CONTROLE                  | Synchronisation lot + deltas      |
| GET      | `/api/v1/qualite/doublons/`                     | ANALYSTE                  | File de revue                     |
| POST     | `/api/v1/qualite/doublons/{id}/fusionner/`      | ANALYSTE                  | Fusion atomique                   |
| GET      | `/api/v1/qualite/anomalies/`                    | ANALYSTE                  | Liste filtrable                   |
| GET      | `/api/v1/qualite/sante/`                        | ANALYSTE, DECIDEUR        | Indice de santé                  |
| GET      | `/api/v1/analyse/repartition/?niveau=fokontany` | ANALYSTE, DECIDEUR        | GeoJSON + indicateurs             |
| GET      | `/api/v1/analyse/recapture/`                    | ANALYSTE                  | Estimation parc réel             |
| POST     | `/api/v1/scenarios/`                            | ANALYSTE                  | Simulation                        |
| POST     | `/api/v1/quotas/{id}/decider/`                  | DECIDEUR (+TOTP)          | Décision                         |
| GET      | `/api/v1/previsions/?zone=`                     | ANALYSTE, DECIDEUR        | Prévision + suffisance           |
| POST     | `/api/v1/assistant/`                            | ANALYSTE, DECIDEUR        | Question en langage naturel       |
| GET      | `/api/v1/audit/`                                | AUDITEUR                  | Journal                           |
| GET      | `/api/v1/audit/verify/`                         | AUDITEUR                  | Vérification d'intégrité       |
| GET      | `/api/v1/audit/sceaux/`                         | public                    | Racines Merkle publiées          |
| GET      | `/v/{token}`                                    | public                    | Vérification citoyenne           |
| POST     | `/api/v1/public/signalements/`                  | public (rate-limited)     | Signalement                       |

Documentation interactive : `/api/docs/` (drf-spectacular).

---

## 15. Plan d'exécution 48 h

### Équipe type (4–5 personnes)

| Rôle                                      | Responsabilités                                                 |
| ------------------------------------------ | ---------------------------------------------------------------- |
| **Lead back (Django)**               | Modèles, contraintes, audit, signature, API registre            |
| **Lead front (Angular)**             | Back-office, tableau de bord, carte, simulateur                  |
| **PWA / terrain**                    | Scan, vérification hors ligne, Dexie, sync                      |
| **Data / IA**                        | Import, doublons, anomalies, recapture, quotas, prévisions      |
| **PO / Pitch** (peut être partagé) | Cadrage, données de démo, scénario, slides, tests utilisateur |

### Calendrier aligné sur le déroulé officiel

| Phase                    | Créneau | Livrables                                                                                                                                                                      |
| ------------------------ | -------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| **Lancement**      | H0–H4   | Lecture règles + jeu de données ; mapping colonnes → modèle ; squelettes Django/Angular dans Docker ; contrat d'API figé (OpenAPI) ; maquette écran agent                |
| **Socle**          | H4–H12  | Modèles + migrations + contraintes ; import + rapport ; auth/RBAC ; enrôlement ; génération QR FT1 + PDF autocollant                                                       |
| **Socle**          | H12–H24 | PWA scan + vérif hors ligne ; sync ; audit chaîné + trigger ; fiche 360° ; **démo partielle au point mentor H24**                                                   |
| **Intelligence**   | H24–H34 | Doublons + file de revue ; règles d'anomalies ; carte de répartition ; recapture                                                                                             |
| **Intelligence**   | H34–H44 | Simulateur de quotas + décision ; prévisions + suffisance ; sceau Merkle + endpoint verify ; page citoyenne ; assistant IA (si temps) ; tests sur le jeu de données complet |
| **Démonstration** | H44–H48 | Gel du code à H44 ; répétition du pitch ×3 ; vidéo de secours de la démo ; slides                                                                                        |

**Règle de priorisation (MoSCoW)** :

- **Must** : import, registre, QR signé, contrôle hors ligne, conformité, audit chaîné, doublons, carte, quota.
- **Should** : prévision + suffisance, recapture, sceau Merkle, page citoyenne.
- **Could** : assistant IA, rapport PDF, contrôles ciblés, i18n malgache.
- **Won't (pendant les 48 h)** : USSD réel, paiement des taxes, application native.

---

## 16. Scénario de démonstration au jury

Durée cible : **5 minutes de démo + 2 minutes de pitch**.

1. **Le problème en un chiffre** (15 s) : « Le jeu de données contient N véhicules… dont X % de fiches incomplètes et Y doublons. Voici l'indice de santé du registre : 61 %. »
2. **Fiabiliser** (45 s) : file des doublons → fusion d'un cas réel → l'indice passe à 74 %. L'anomalie « conducteur sur 2 véhicules » s'affiche avec son explication.
3. **Identifier** (30 s) : enrôlement express → impression de l'autocollant QR.
4. **Contrôler sans réseau** (60 s) : **mode avion activé devant le jury** → scan → 🟢 en < 3 s. Scan d'un QR falsifié (payload modifié à la main) → 🔴 « Signature invalide ». Scan d'un véhicule à l'autorisation expirée → 🟠. Réactivation du réseau → synchronisation visible.
5. **Comprendre** (45 s) : carte par fokontany, couche « observé », estimation capture-recapture : « Le registre déclare 1 200 tuk-tuk, nous estimons qu'environ 1 450 circulent réellement. »
6. **Réguler et anticiper** (60 s) : simulateur → le décideur bouge un curseur → quota recalculé → décision validée avec TOTP. Prévision : « Saturation probable du secteur X entre mars et juin 2027 — fiabilité : partielle. »
7. **Confiance** (30 s) : altération d'une ligne d'audit en SQL → `/audit/verify` → « Maillon 4 812 corrompu ». **Moment fort.**
8. **Citoyen** (15 s) : scan avec un téléphone quelconque → « Véhicule autorisé ✓ jusqu'au 30/06/2027 ».

Phrase de clôture : *« FANTARO 501 ne remplace pas la décision de la commune : il lui donne, pour la première fois, des données fiables, vérifiables et traçables pour décider. »*

---

## 17. Modèle de déploiement réaliste à Tamatave

### Phases

| Phase                         | Durée    | Contenu                                                                                                     |
| ----------------------------- | --------- | ----------------------------------------------------------------------------------------------------------- |
| **0. Pilote**           | 2 mois    | 1 arrondissement, 5 agents, 1 guichet ; calibrage des paramètres de quota par une petite enquête          |
| **1. Recensement**      | 3 mois    | Campagne d'enrôlement par secteurs (stands mobiles, avec les associations/coopératives) ; autocollants QR |
| **2. Généralisation** | 3–6 mois | Toute la commune ; contrôles réguliers ; premiers rapports au conseil                                     |
| **3. Régulation**      | Ensuite   | Quotas fondés sur 6–12 mois de données ; réplication dans d'autres communes (multi-tenant)              |

### Besoins matériels (ordre de grandeur, à chiffrer avec la commune)

- 1 serveur (ou VPS chez un hébergeur national) + sauvegarde hors site.
- Smartphones Android d'entrée de gamme pour les agents (la PWA fonctionne sur des appareils modestes).
- Imprimante d'étiquettes vinyle résistantes à l'humidité (climat côtier) + plastification des cartes conducteurs.
- Forfaits data agents (faible consommation : synchronisation par deltas de quelques Ko).

### Facteurs clés de succès

- **Adhésion des conducteurs** : l'autocollant devient un **gage de confiance pour les passagers** (vérification citoyenne) → le conducteur a intérêt à être en règle.
- **Formation** des agents : 1 demi-journée ; interface en 3 boutons.
- **Gouvernance des données** : un référent données à la mairie, rôle Auditeur indépendant.
- **Interopérabilité** : export CSV/API pour les services fiscaux ou la police nationale si convention.
- **Pérennité** : code open source, documentation, stack connue des développeurs locaux (Django/Angular).

---

## 18. Correspondance avec la grille du jury

| Critère                              | Poids | Ce que FANTARO démontre                                                                                                                 |
| ------------------------------------- | ----- | ---------------------------------------------------------------------------------------------------------------------------------------- |
| Pertinence et impact sur la ville     | 25 %  | Couvre les **8 besoins** ; chiffres réels issus du jeu de données ; décision de quota opérationnelle                           |
| Fonctionnalité du prototype          | 25 %  | Démo de bout en bout sur le jeu fourni, **mode avion en direct**                                                                  |
| Innovation et exploitation de l'IA    | 20 %  | Doublons adaptés aux noms malgaches, anomalies explicables, **capture-recapture**, prévision avec suffisance, assistant encadré |
| Faisabilité du déploiement réel    | 15 %  | Plan en 4 phases, matériel bas coût, PWA sans store, hors ligne                                                                        |
| Sécurité et fiabilité des données | 10 %  | QR signés, contrôles signés, **audit chaîné + sceau Merkle**, chiffrement, 2FA, contraintes en base                           |
| Présentation et démonstration       | 5 %   | Scénario scénarisé de 8 temps forts, vidéo de secours                                                                                |

---

## 19. Risques et parades

| Risque                                                   | Parade                                                                                                                            |
| -------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------- |
| Jeu de données de mauvaise qualité ou format inattendu | Pipeline d'ingestion tolérant + rapport → **transformer le problème en démonstration** de la valeur de la fiabilisation |
| Absence de limites géographiques des fokontany          | Grille hexagonale H3 en repli                                                                                                     |
| Peu d'historique pour prévoir                           | Indicateur de suffisance + intervalles larges assumés                                                                            |
| Scan QR lent sur certains téléphones                   | Saisie du code court avec chiffre de Damm                                                                                         |
| Réseau du lieu du hackathon instable                    | Tout tourne en local via Docker ; LLM optionnel avec repli                                                                        |
| Manque de temps                                          | MoSCoW strict, gel à H44, vidéo de secours                                                                                      |
| Perception « outil de répression »                    | Positionner la vérification citoyenne et la sécurité des passagers ; les quotas restent une **décision humaine**        |
| Fuite de la clé de signature                            | Rotation via `kid`, révocation de la clé, ré-émission des QR ; stockage hors dépôt                                        |

---

*Document de conception — FANTARO 501 · Hackathon Smart Mobility 501 · Tamatave, décembre 2026.*
