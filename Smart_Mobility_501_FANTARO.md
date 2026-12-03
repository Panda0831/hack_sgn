# FANTARO 501 — Diagramme

> **Hackathon Smart Mobility 501 — Grand Salon du Numérique Tamatave**
---
## 1. Diagrammes UML complets

### 1.1 Diagramme de cas d'utilisation

```mermaid
flowchart LR
    AE(["Agent d'enrôlement"])
    AC(["Agent de contrôle"])
    AN(["Analyste"])
    DE(["Décideur"])
    AU(["Auditeur"])
    PA(["Passager (sans compte)"])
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
        U14["Vérifier une carte conducteur (public)"]
        U15["Signaler un problème"]
        U16["Gérer utilisateurs, appareils, clés"]
    end
    AE --> U1 & U2 & U3
    AC --> U4 & U5 & U6
    AN --> U7 & U8 & U9 & U11 & U12
    DE --> U8 & U10 & U11 & U12
    AU --> U13
    PA --> U14
    CI --> U15
    AD --> U16
```

### 1.2 Diagramme de classes (modèle de domaine complet)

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

| #   | Invariant                                                                                                                       | Mise en œuvre                                                                                                              |
| --- | ------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------- |
| I1  | Un véhicule enregistré a **exactement une** propriété ouverte (`date_fin IS NULL`) après chaque opération métier | Au plus une en base via contrainte unique partielle ; création/transfert atomique vérifiant qu'il en reste exactement une |
| I2  | Un conducteur a **au plus une** affectation `PRINCIPAL` ouverte                                                         | Contrainte unique partielle                                                                                                 |
| I3  | Pas de chevauchement de périodes d'affectation pour un même couple                                                            | `ExclusionConstraint` PostgreSQL (`daterange && `)                                                                      |
| I4  | Une `Propriete` a soit une Personne soit une Organisation (XOR)                                                               | `CheckConstraint`                                                                                                         |
| I5  | `date_expiration > date_delivrance`                                                                                           | `CheckConstraint`                                                                                                         |
| I6  | Un `CredentialQR` concerne exactement un véhicule **ou** un conducteur ; un seul credential actif par sujet            | `CheckConstraint` XOR sur les deux FK + une contrainte unique partielle par FK                                            |
| I7  | `code_public` unique et chiffre de Damm valide                                                                                | `unique=True` + validateur                                                                                                |
| I8  | `cin_index_hmac` unique pour une personne active                                                                              | Contrainte unique partielle                                                                                                 |
| I9  | Le nombre d'autorisations actives d'une zone ≤ `Quota.valeur_decidee`                                                        | Vérifié dans la transaction de délivrance (verrou sur le quota)                                                          |
| I10 | `EvenementAudit` append-only, `seq` continu                                                                                 | Trigger + verrou consultatif                                                                                                |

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

### 1.4 Diagramme d'états — Contrôle hors ligne

```mermaid
stateDiagram-v2
    [*] --> SAISI_LOCAL : scan + saisie
    SAISI_LOCAL --> SIGNE : signature clé appareil
    SIGNE --> EN_FILE : stocké dans SQLite chiffré
    EN_FILE --> ENVOYE : réseau disponible
    ENVOYE --> ACCEPTE : signature OK + UUID nouveau
    ENVOYE --> DEJA_RECU : UUID déjà connu (idempotence)
    ENVOYE --> REJETE : signature invalide / appareil révoqué
    ENVOYE --> EN_FILE : erreur réseau (retry exponentiel)
    ACCEPTE --> [*]
    DEJA_RECU --> [*]
    REJETE --> [*]
```

### 1.5 Diagramme de séquence — Contrôle terrain sans réseau

```mermaid
sequenceDiagram
    autonumber
    actor Agent
    participant App as App mobile React Native
    participant DBL as SQLite SQLCipher (chiffré)
    participant API as API Django
    participant DB as PostgreSQL

    Agent->>App: Scanne QR véhicule
    App->>App: Décode FT1 + vérifie signature Ed25519 (clé publique)
    App->>DBL: Cherche révocation + données minimales en cache
    DBL-->>App: Statuts et dates connus à la dernière synchronisation
    Agent->>App: Scanne carte conducteur
    App->>App: Vérifie affectation + certificat + autorisation + zone
    App-->>Agent: Résultat + motifs; données périmées = « à vérifier »
    Agent->>App: Valide le contrôle (+ infractions, photo si nécessaire)
    App->>App: UUID v7 + GPS + signature appareil
    App->>DBL: Ajoute à la file de synchronisation chiffrée
    Note over App,API: … plus tard, réseau retrouvé …
    App->>API: POST /sync/controles (lot)
    API->>API: Vérifie signatures + appareil actif
    API->>DB: BEGIN; INSERT ... ON CONFLICT (id) DO NOTHING; audit; COMMIT
    API-->>App: {acceptes, deja_recus, rejetes} + delta révocations + delta registre
    App->>DBL: Supprime uniquement les contrôles acquittés; applique les deltas
```

### 1.6 Vérification publique de la carte conducteur

Le passager scanne le QR de la carte depuis le navigateur de son téléphone,
sans installer d'application ni créer de compte. Le QR ouvre une page publique
qui charge l'état courant du titre et les quelques informations nécessaires
pour reconnaître le chauffeur : nom affiché, photo autorisée et type de
véhicule. Ces informations ne sont pas encodées en clair dans le QR.

```mermaid
sequenceDiagram
    autonumber
    actor Passager
    participant Web as Page publique (navigateur)
    participant API as API Django
    participant DB as PostgreSQL

    Passager->>Web: Scanne le QR de la carte conducteur
    Web->>API: POST /api/v1/public/qr/verify {credential}
    API->>API: Vérifie signature, expiration et révocation
    API->>DB: Lit l'état courant du titre
    DB-->>API: État minimal
    API-->>Web: authenticité + état + nom affiché + photo autorisée + type véhicule
    Web-->>Passager: statut vérifié en ligne + informations publiques minimales
```

La réponse publique est une liste blanche limitée à `authenticite`
(`authentique` ou `non_authentique`), `statut_titre` (`valide`, `suspendu`,
`expire`, `revoque` ou `inconnu`), `verifie_le`, `nom_affiche`, `photo_url`
autorisée et `type_vehicule`. Elle ne révèle jamais de CIN, téléphone,
adresse, date de naissance, propriétaire, immatriculation ou historique de
contrôle. Le statut du titre reste distinct de l'authenticité du QR : un QR
authentique peut correspondre à un titre expiré, suspendu ou révoqué.

La photo n'est exposée qu'avec le consentement ou la base légale validée par le
projet; elle peut être retirée sans invalider le statut du titre. Les images
sont débarrassées de leurs métadonnées EXIF et ne sont pas indexées par les
moteurs de recherche. La vérification publique est en ligne : sans connexion,
la page indique que l'état actuel ne peut pas être vérifié et ne présente
jamais un ancien résultat positif comme une validation à jour. L'endpoint est
limité en débit et ses journaux ne conservent ni QR complet ni identifiant
permettant de suivre les passagers.

### 1.7 Diagramme de séquence — Enrôlement et émission du QR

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

### 1.8 Diagramme de séquence — Décision de quota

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

### 1.9 Diagramme de composants / déploiement

```mermaid
flowchart TB
    subgraph Terrain
        T1["Smartphones Android agents<br/>App React Native FANTARO"]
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

### 1.10 Protection du cache hors ligne (obligatoire)

Le cache terrain contient des données opérationnelles sensibles. La sécurité
repose sur le chiffrement au repos, la minimisation des données, une durée de
fraîcheur explicite et une suppression vérifiable.

| Données locales | Règles |
| --- | --- |
| Référentiel nécessaire aux contrôles (états, dates, affectations, révocations et identifiants techniques) | Limité aux zones et fonctions autorisées de l'agent; aucune CIN, adresse ou donnée de contact. Une photo n'est mise en cache que si le contrôle d'identité l'exige et que l'accès est autorisé. |
| Base locale et file des contrôles non synchronisés | SQLite chiffré avec SQLCipher; clé aléatoire conservée dans le Keychain iOS / Android Keystore via le stockage sécurisé de la plateforme, jamais dans le code, les préférences ou la base elle-même. La clé privée de signature de l'appareil reste non exportable dans le stockage sécurisé de la plateforme, matériel si disponible. |
| Instantané de vérification | Synchronisation requise au moins toutes les 24 h pour afficher un état comme récent. L'instantané est supprimé après 7 jours sans synchronisation; avant suppression, les résultats issus d'un instantané de plus de 24 h sont affichés « à vérifier » avec la date de dernière synchronisation, jamais « valide » comme état courant. |
| Contrôles en attente d'envoi | Conservés chiffrés jusqu'à l'accusé de réception serveur; aucune suppression automatique en cas d'erreur réseau ou de rejet. Les rejets restent visibles à l'agent pour résolution. |

L'application se verrouille après 5 minutes d'inactivité et exige une
réauthentification locale pour rouvrir le cache. Les bases et clés sont exclues
des sauvegardes non chiffrées du système. La déconnexion purge l'instantané et
les données de session; les contrôles non synchronisés restent chiffrés sur
l'appareil, inaccessibles sans réauthentification, jusqu'à leur envoi ou à une
suppression explicitement confirmée. Une révocation d'appareil bloque ses
futures synchronisations; l'effacement distant ne peut être garanti tant que
l'appareil reste hors ligne.

Les QR complets, clés, données personnelles et payloads de contrôle ne doivent
pas apparaître dans les journaux, outils analytiques ou rapports de plantage.
La perte de fraîcheur du cache, l'absence de données et l'impossibilité de
vérifier une révocation doivent produire « à vérifier », jamais un résultat
conforme par défaut.

---

*Document de conception — FANTARO 501 · Hackathon Smart Mobility 501 · Tamatave, décembre 2026.*
