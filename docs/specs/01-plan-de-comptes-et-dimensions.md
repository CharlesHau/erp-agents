# Spécification – Plan de comptes et dimensions financières

> Application de gestion financière inspirée de Microsoft Dynamics 365 Finance.
> Document de synthèse issu du travail de simulation d'un groupe de cabinets d'expertise comptable multi-pays (référentiel « simulation D365 », version de décembre 2026).
> Toutes les données (entités, agences, montants) sont fictives.

## 1. Objet et périmètre

Ce document fixe le **plan de comptes**, la **structure de compte** et les **valeurs des dimensions financières** de l'application. Il reprend le référentiel construit et éprouvé pendant la simulation : deux exercices complets (01/07/2024 – 30/06/2026), quatre entités juridiques, environ 2,7 millions de lignes d'écriture, plus une revue de type commissariat aux comptes qui a fait ressortir des exigences de contrôle.

Il couvre :

- l'organisation juridique et analytique (entités, agences) ;
- le plan de comptes partagé et ses règles de saisie ;
- les six dimensions financières et leurs valeurs ;
- la hiérarchie de reporting (natures) ;
- les groupes de tiers (comptes collectifs) ;
- les comptes statistiques de suivi des temps et des boni/mali ;
- les exigences de contrôle à intégrer au paramétrage ;
- les points ouverts.

Il ne couvre pas la paie individuelle, les immobilisations au-delà des comptes, la TVA détaillée ni les codes banque.

## 2. Principes directeurs

1. **Un plan de comptes unique**, partagé par toutes les entités juridiques, comme le « plan de comptes » de D365 : comptes principaux à 6 chiffres, alignés sur le PCG français, complétés de sous-comptes « cabinet ». Les entités étrangères utilisent le même plan ; leurs spécificités locales passent par des paramètres, pas par des comptes différents.
2. **Une structure de compte unique**, dans cet ordre :
   `Compte principal – Agence – Nature de reporting – Type de mission – Ligne de service – Nature de flux – Interco`
3. **Des règles par compte**, sur le modèle des structures de compte et règles avancées de D365 : chaque dimension est obligatoire, facultative, fixée ou interdite selon le compte (section 6).
4. **La nature de reporting est portée par le compte** (« nature fixe ») : elle n'est jamais saisie, elle est dérivée du compte principal. C'est elle qui alimente le compte de résultat de gestion.
5. **Les comptes de classe 8 sont statistiques.** Ils portent les heures et les boni/mali de mission et n'apparaissent dans aucun état financier.
6. **Montants signés** : un seul montant en devise comptable (positif au débit, négatif au crédit), plus le montant en devise de transaction et le taux.

## 3. Organisation

### 3.1 Entités juridiques

| Code | Pays | Devise comptable | Rôle | Agences | Simulée |
|---|---|---|---|---|---|
| FR01 | France | EUR | Société mère, porte le siège et les fonctions centrales | PAR, LYO, BOR, LIL, NAN, MAR, SIEGE | Oui |
| BE01 | Belgique | EUR | Filiale | BRU, LIE | Oui |
| LU01 | Luxembourg | EUR | Filiale | LUX | Oui |
| CH01 | Suisse | CHF | Filiale | GEN, LAU | Oui |
| FR02 | France | EUR | Cabinet racheté (Toulouse), acquisition par titres | TLS | Non (référentiel seulement) |

Groupe consolidé en euros : compte de résultat au taux moyen mensuel, bilan au taux de clôture, capitaux propres au taux historique.

### 3.2 Agences (valeurs de la dimension Agence)

Chaque agence appartient à une seule entité : la combinaison est contrôlée à la saisie.

| Code | Entité | Ville | Rôle | Part du CA de l'entité |
|---|---|---|---|---|
| PAR | FR01 | Paris | Cœur d'activité, siège opérationnel | 55 % |
| LYO | FR01 | Lyon | Pôle industrie | 13 % |
| BOR | FR01 | Bordeaux | Pôle viticulture et agriculture | 10 % |
| LIL | FR01 | Lille | Pôle commerce, transport et restructuration | 9 % |
| NAN | FR01 | Nantes | Pôle social et artisanat | 8 % |
| MAR | FR01 | Marseille | Pôle TPE, tourisme et maritime | 5 % |
| SIEGE | FR01 | Paris | Fonctions centrales (direction, DAF, IT, RH) | 0 % |
| BRU | BE01 | Bruxelles | Agence principale Belgique | 75 % |
| LIE | BE01 | Liège | Agence régionale | 25 % |
| LUX | LU01 | Luxembourg | Agence unique | 100 % |
| GEN | CH01 | Genève | Agence principale Suisse | 65 % |
| LAU | CH01 | Lausanne | Agence régionale | 35 % |
| TLS | FR02 | Toulouse | Cabinet racheté, agence unique | 100 % |

## 4. Dimensions financières

| Ordre | Dimension | Code technique | Rôle | Nombre de valeurs |
|---|---|---|---|---|
| 1 | Agence | `Agence` | Centre de profit : implantation qui porte le CA et les coûts | 13 |
| 2 | Nature de reporting | `NatureReporting` | Rubrique du compte de résultat de gestion, dérivée du compte | 40 (dont 7 en-têtes) |
| 3 | Type de mission | `TypeMission` | Nature de la prestation vendue | 20 |
| 4 | Ligne de service | `LigneService` | Métier (comptabilité, social, juridique, audit, conseil) | 7 |
| 5 | Nature de flux | `NatureFlux` | Nature du mouvement de trésorerie, sur les comptes de banque et de caisse | 10 |
| 6 | Interco | `Interco` | Entité partenaire d'une opération intragroupe | 5 (+ 999) |

Ne sont **pas** des dimensions financières, mais des attributs portés par la ligne d'écriture : le numéro de mission (`ProjId`), le collaborateur (`Worker`, matricule), la quantité (`Quantity`, heures), le segment du client et l'agence du client. Ils viennent des sous-ledgers (projets, ressources, clients) et servent à l'analyse sans alourdir la structure de compte.

### 4.1 Agence

Valeurs : voir 3.2. `SIEGE` porte les fonctions centrales de FR01 (direction, DAF, IT, RH) et n'a pas de CA. Obligatoire sur tous les comptes.

### 4.2 Ligne de service

| Code | Libellé | Usage |
|---|---|---|
| CO | Comptabilité | Honoraires et coûts du métier |
| SO | Social | Idem |
| JU | Juridique | Idem |
| AU | Audit | Idem |
| CS | Conseil | Idem |
| ST | Structure | Frais de structure non rattachables à un métier |
| AT | Autre | Produits et charges sans métier (refacturations intragroupe, produits divers) |

### 4.3 Type de mission

La ligne de service se **dérive** du type de mission (les deux premières lettres) : à paramétrer comme une dimension dérivée, pour supprimer toute incohérence.

| Code | Ligne de service | Libellé | Compte de produit | Facturation | Méthode d'encours (IFRS 15) |
|---|---|---|---|---|---|
| CO_TEN | CO | Tenue comptable | 706100 | Forfait mensuel | DAF |
| CO_REV | CO | Révision et établissement des comptes | 706100 | Forfait annuel, facturé à la clôture | AVH |
| CO_FIS | CO | Déclarations fiscales | 706100 | Forfait annuel | AVH |
| CO_CNS | CO | Consolidation | 706500 | Ponctuel | AVH |
| SO_PAI | SO | Paie | 706100 | Forfait mensuel par bulletin | DAF |
| SO_CNS | SO | Conseil social et RH | 706500 | Régie | DAF |
| JU_APP | JU | Approbation des comptes | 706100 | Forfait annuel | AVH |
| JU_OPS | JU | Opérations sur capital, créations | 706500 | Ponctuel | JAL |
| AU_CAC | AU | Commissariat aux comptes | 706100 | Forfait annuel (mandat de 6 ou 3 exercices) | AVH |
| AU_CON | AU | Audit contractuel | 706500 | Ponctuel | AVH |
| CS_RST | CS | Restructuration et prévention | 706500 | Régie | DAF |
| CS_TRA | CS | Transmission et évaluation | 706500 | Ponctuel | AVH |
| CS_GES | CS | Conseil en gestion | 706500 | Régie | DAF |
| CO_GEN | CO | Comptabilité – non affecté |  | Coûts seulement | — |
| SO_GEN | SO | Social – non affecté |  | Coûts seulement | — |
| JU_GEN | JU | Juridique – non affecté |  | Coûts seulement | — |
| AU_GEN | AU | Audit – non affecté |  | Coûts seulement | — |
| CS_GEN | CS | Conseil – non affecté |  | Coûts seulement | — |
| ST_STR | ST | Frais de structure |  | Coûts seulement | — |
| — | AT | Autre (sans type de mission) | 708800, 74 à 78 | Pas d'honoraires | — |

Méthodes d'encours : **DAF** droit à facturer (CA = facturé, ou heures × taux contractuel en régie) ; **AVH** avancement par les heures, plafonné à 95 % avant achèvement ; **JAL** jalons (50 / 50). Les codes `<LS>_GEN` et `ST_STR` portent les coûts non affectés à une mission.

### 4.4 Nature de flux

Obligatoire sur les comptes de banque et de caisse (512100, 512200, 512400, 530000), interdite ailleurs. Elle permet de produire le tableau des flux de trésorerie directement depuis la banque.

| Code | Libellé |
|---|---|
| ENC_CLI | Encaissement client |
| DEC_FRS | Décaissement fournisseur |
| DEC_IMM | Décaissement sur immobilisations |
| DEC_SAL | Virement des salaires |
| DEC_SOC | Paiement des organismes sociaux |
| DEC_FIS | Paiement des impôts et de la TVA |
| FIN_EMP | Emprunts : tirages et remboursements |
| FRAIS_BQ | Frais bancaires |
| TRF_INT | Virement interne entre comptes |
| INTERCO | Flux avec une entité du groupe |

### 4.5 Interco

| Code | Signification |
|---|---|
| 999 | Hors groupe (valeur par défaut) |
| FR01, FR02, BE01, LU01, CH01 | Entité partenaire de l'opération |

Obligatoire sur les comptes de résultat et les comptes de tiers susceptibles de porter de l'intragroupe ; il alimente le rapprochement des comptes réciproques et les éliminations de consolidation.

### 4.6 Nature de reporting (hiérarchie de gestion)

Deux niveaux : un en-tête par grande rubrique (non saisissable), et des natures de détail rattachées aux comptes.

| Code | Libellé | Regroupement | Comptes rattachés |
|---|---|---|---|
| **AM00** | **4 - Dotations aux ammo.** | en-tête | |
| AM01 | Dotations aux amo. | AM00 | 681110, 681120, 681500, 781500 |
| **CA00** | **1 - Chiffre affaires** | en-tête | |
| CA01 | Honoraires récurrents | CA00 | 706100, 709000 |
| CA02 | Débours et déplacements clientèle | CA00 | 622700, 625110 |
| CA23 | Honoraires non récurrents | CA00 | 706500 |
| CA24 | Sous-Traitance Vendue | CA00 | 706600 |
| CA26 | Sous-Traitance Achetée | CA00 | 604000, 611000 |
| CA27 | Variation En-Cours (+/-) | CA00 | 706300, 706400 |
| CA50 | Débours et frais refacturés produits | CA00 | 708100 |
| CA51 | Production immobilisée | CA00 | 721000 |
| **EX00** | **5 -  Except. Et Financier** | en-tête | |
| EX18 | Prod. (-) ou (+) Financier | EX00 | 661100, 661500, 665000, 666000, 761100, 763000, 763800, 764000, 765000, 766000, 768000 |
| EX19 | Prod. (-) ou (+) Excep. | EX00 | 672000, 675000, 678000, 741000, 772000, 775000, 778000 |
| **FI00** | **3 - Frais Généraux** | en-tête | |
| FI10 | Informatique | FI00 | 606800, 613520, 615610, 626200, 651000 |
| FI11 | Locaux | FI00 | 606100, 613200, 614000, 615200 |
| FI12 | Bureaux / Fournitures | FI00 | 606400, 613500, 615620, 626100 |
| FI13 | Formation / Documentation | FI00 | 618100, 618300, 618500 |
| FI14 | Impôts & Taxes | FI00 | 631100, 633300, 635110, 635120, 637800 |
| FI17 | Autres Frais Généraux | FI00 | 616000, 622600, 622800, 627000, 628100, 658000, 708800, 758000 |
| FI25 | Marketing & Développement | FI00 | 623100, 623400, 623600, 625700 |
| **FP00** | **2 - Frais de personnel** | en-tête | |
| FP04 | Production | FP00 | 641100, 641110, 641120 |
| FP05 | Administratif | FP00 | 641500, 641510, 641520, 648000 |
| FP06 | Charges sociales production | FP00 | 645100, 645110, 645120 |
| FP07 | Personnel Extérieur | FP00 | 621100, 621400, 708400 |
| FP08 | Charges sociales administratif | FP00 | 645500, 645510, 645520, 647500 |
| FP28 | Participation des Salariés | FP00 | 691000 |
| FP31 | Associés | FP00 | 653000 |
| **IS00** | **6 - Impots sur les sociétés** | en-tête | |
| IS20 | IS | IS00 | 695100, 695200 |
| PR08 | Redevance IEO | ? (à préciser) | 651200 |
| PR09 | Déplacements hors clientèle | ? (à préciser) | 625120 |
| PR16 | Dépréciation des créances | ? (à préciser) | 654000, 681740, 781740 |
| **HE00** | **7 - Statistiques heures (hors P&L)** | en-tête | |
| HE01 | Heures facturables | HE00 | 860100 |
| HE02 | Heures non facturables | HE00 | 860200 |
| HE03 | Absences | HE00 | 860300 |
| HE04 | Boni / mali de mission | HE00 | 861000, 862000 |

Remarques :

- **HE00** (heures, boni/mali) est une rubrique statistique : elle ne doit jamais apparaître dans le compte de résultat ni dans un état financier.
- Les natures **PR** (redevance réseau, déplacements hors clientèle, dépréciation des créances) n'ont pas encore de regroupement : voir les points ouverts.
- 708800 (refacturations intragroupe) est rangé en FI17 « Autres frais généraux », en diminution des charges : l'élimination de consolidation ne modifie donc aucun total.

## 5. Groupes de tiers et comptes collectifs

Équivalent des profils de comptabilisation clients et fournisseurs de D365.

| Type | Groupe | Libellé | Compte collectif | Conditions de paiement | Traitement TVA |
|---|---|---|---|---|---|
| Client | CLI-FR | Clients France | 411100 | 30 jours, ou prélèvement à 10 jours pour les forfaits TPE | TVA France |
| Client | CLI-ETR | Clients étrangers | 411200 | 45 jours | Autoliquidation (UE) ou exonération (hors UE) |
| Client | CLI-GRP | Clients intragroupe | 411900 | 30 jours | Selon pays |
| Fournisseur | FRS-FR | Fournisseurs France | 401100 | 30 à 45 jours | TVA déductible 20 % |
| Fournisseur | FRS-ETR | Fournisseurs étrangers (SaaS…) | 401200 | 30 jours | Autoliquidation (445200 / 445662) |
| Fournisseur | FRS-IMMO | Fournisseurs d'immobilisations | 404000 | 45 jours | TVA déductible sur immobilisations (445620) |
| Fournisseur | FRS-GRP | Fournisseurs intragroupe | 401900 | 30 jours | Selon pays |
| Fournisseur | FRS-SAL | Salariés (notes de frais) | 421200 | Remboursement hebdomadaire par virement | TVA déductible sur justificatif |

Comptes clients complémentaires : 416000 (clients douteux, reclassement après impayé), 418200 (factures à établir), 419100 (acomptes reçus, imputés sur facture), 487000 (produits constatés d'avance).

## 6. Plan de comptes

### 6.1 Lecture du tableau

Colonnes de règles d'axes : **O** obligatoire · **F** facultatif · **–** interdit · **AT** fixé à la valeur AT · **O≠AT** obligatoire, valeur AT exclue.

- *Type* : Actif, Passif, Actif/Passif (solde de sens variable), Capitaux propres, Charge, Produit, Statistique.
- *Nature* : nature de reporting fixe du compte (comptes de résultat et classe 8).
- *Origine* : PCG, PCG sous-compte cabinet, extension cabinet, compte fictif de classe 8.
- *Contrôle* : collectif auxiliaire, saisie manuelle bloquée, compte à solder à la clôture, etc.
- *Événement* : code de l'événement métier qui mouvemente le compte dans le moteur (C = clôture, G = groupe, P = paie, I = immobilisations, F = financement, T = trésorerie, V = ventes, H = heures).

### 6.2 Classe 1 – Capitaux propres, provisions et emprunts

| Compte | Libellé | Type | Origine | Nature | Agence | LS | TM | Flux | Interco | Contrôle | Événement / remarque |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 101300 | Capital souscrit, appelé, versé | Capitaux propres | PCG |  | O | – | – | – | – |  |  |
| 106100 | Réserve légale | Capitaux propres | PCG |  | O | – | – | – | – |  |  |
| 106800 | Autres réserves | Capitaux propres | PCG |  | O | – | – | – | – |  |  |
| 110000 | Report à nouveau créditeur | Capitaux propres | PCG |  | O | – | – | – | – |  |  |
| 119000 | Report à nouveau débiteur | Capitaux propres | PCG |  | O | – | – | – | – |  |  |
| 120000 | Résultat de l'exercice (bénéfice) | Capitaux propres | PCG |  | O | – | – | – | – |  |  |
| 129000 | Résultat de l'exercice (perte) | Capitaux propres | PCG |  | O | – | – | – | – |  |  |
| 151100 | Provisions pour litiges | Passif | PCG |  | O | – | – | – | – |  | C05 |
| 151500 | Provisions pour pertes à terminaison | Passif | PCG |  | O | – | – | – | – |  | C07 |
| 153000 | Provisions pour pensions et obligations similaires | Passif | PCG |  | O | – | – | – | – |  | P09 |
| 164000 | Emprunts auprès des établissements de crédit | Passif | PCG |  | O | – | – | – | – |  | Remboursements : nature de flux FIN_EMP côté banque |
| 165000 | Dépôts et cautionnements reçus | Passif | PCG |  | O | – | – | – | – |  |  |
| 168800 | Intérêts courus sur emprunts | Passif | PCG |  | O | – | – | – | – |  | F01 |

### 6.3 Classe 2 – Immobilisations

| Compte | Libellé | Type | Origine | Nature | Agence | LS | TM | Flux | Interco | Contrôle | Événement / remarque |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 205100 | Logiciels et licences | Actif | PCG |  | O | – | – | – | – | Immobilisation (groupe LOGI) ; saisie manuelle bloquée |  |
| 213500 | Installations générales, agencements | Actif | PCG |  | O | – | – | – | – | Immobilisation (groupe AGEN) ; saisie manuelle bloquée |  |
| 218300 | Matériel de bureau et informatique | Actif | PCG |  | O | – | – | – | – | Immobilisation (groupe INFO) ; saisie manuelle bloquée |  |
| 218400 | Mobilier | Actif | PCG |  | O | – | – | – | – | Immobilisation (groupe MOB) ; saisie manuelle bloquée |  |
| 261000 | Titres de participation | Actif | PCG |  | O | – | – | – | O |  | F02 |
| 275000 | Dépôts et cautionnements versés | Actif | PCG |  | O | – | – | – | – |  | Dépôts de garantie des baux |
| 280510 | Amortissements des logiciels | Actif | PCG |  | O | – | – | – | – | Immobilisation ; saisie manuelle bloquée |  |
| 281350 | Amortissements des agencements | Actif | PCG |  | O | – | – | – | – | Immobilisation ; saisie manuelle bloquée |  |
| 281830 | Amortissements du matériel informatique | Actif | PCG |  | O | – | – | – | – | Immobilisation ; saisie manuelle bloquée |  |
| 281840 | Amortissements du mobilier | Actif | PCG |  | O | – | – | – | – | Immobilisation ; saisie manuelle bloquée |  |

### 6.4 Classe 4 – Comptes de tiers

| Compte | Libellé | Type | Origine | Nature | Agence | LS | TM | Flux | Interco | Contrôle | Événement / remarque |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 401100 | Fournisseurs – France | Passif | PCG |  | O | – | – | – | – | Collectif fournisseurs FRS-FR ; saisie manuelle bloquée |  |
| 401200 | Fournisseurs – étranger | Passif | Ext. cabinet |  | O | – | – | – | – | Collectif fournisseurs FRS-ETR ; saisie manuelle bloquée |  |
| 401900 | Fournisseurs – intragroupe | Passif | Ext. cabinet |  | O | – | – | – | – | Collectif fournisseurs FRS-GRP ; saisie manuelle bloquée |  |
| 404000 | Fournisseurs d'immobilisations | Passif | PCG |  | O | – | – | – | – | Collectif fournisseurs FRS-IMMO ; saisie manuelle bloquée |  |
| 408100 | Fournisseurs – factures non parvenues | Passif | PCG |  | O | – | – | – | – |  | OD de clôture |
| 411100 | Clients – France | Actif | PCG |  | O | – | – | – | – | Collectif clients CLI-FR ; saisie manuelle bloquée | agence du client |
| 411200 | Clients – étranger | Actif | Ext. cabinet |  | O | – | – | – | – | Collectif clients CLI-ETR ; saisie manuelle bloquée |  |
| 411900 | Clients – intragroupe | Actif | Ext. cabinet |  | O | – | – | – | – | Collectif clients CLI-GRP ; saisie manuelle bloquée |  |
| 416000 | Clients douteux ou litigieux | Actif | PCG |  | O | – | – | – | – | Collectif clients (transfert) | Reclassement après X jours d'impayé |
| 418200 | Clients – factures à établir (FAE) | Actif | PCG |  | O | – | – | – | – |  | Encours : contrepartie de 706300 |
| 419100 | Clients – avances et acomptes reçus | Passif | PCG |  | O | – | – | – | – | Collectif clients (acomptes) |  |
| 421000 | Personnel – rémunérations dues | Passif | PCG |  | O | – | – | – | – |  |  |
| 421200 | Personnel – notes de frais à rembourser | Passif | Ext. cabinet |  | O | – | – | – | – | Collectif fournisseurs FRS-SAL | P08 |
| 428200 | Dettes provisionnées pour congés payés | Passif | PCG |  | O | – | – | – | – |  |  |
| 428400 | Dettes provisionnées pour participation des salariés | Passif | PCG |  | O | – | – | – | – |  |  |
| 428600 | Personnel – autres charges à payer (primes) | Passif | PCG |  | O | – | – | – | – |  | P07 |
| 431000 | Sécurité sociale (URSSAF) | Passif | PCG |  | O | – | – | – | – |  |  |
| 437100 | Autres organismes sociaux (retraite, prévoyance) | Passif | PCG |  | O | – | – | – | – |  |  |
| 438200 | Charges sociales sur congés payés | Passif | PCG |  | O | – | – | – | – |  |  |
| 438600 | Organismes sociaux – charges sur primes à payer | Passif | PCG |  | O | – | – | – | – |  | P07 |
| 444000 | État – impôt sur les bénéfices | Passif | PCG |  | O | – | – | – | – |  |  |
| 444100 | État – acomptes d'impôt sur les bénéfices | Actif | Ext. cabinet |  | O | – | – | – | – |  | C04 |
| 445200 | TVA due intracommunautaire (autoliquidation) | Passif | PCG |  | O | – | – | – | – |  | Achats UE et services étrangers |
| 445510 | TVA à décaisser | Passif | PCG |  | O | – | – | – | – |  |  |
| 445620 | TVA déductible sur immobilisations | Actif | PCG |  | O | – | – | – | – |  | Agence héritée de la ligne d'origine |
| 445660 | TVA déductible sur autres biens et services | Actif | PCG |  | O | – | – | – | – |  | Agence héritée de la ligne d'origine |
| 445662 | TVA déductible intracommunautaire (autoliquidation) | Actif | PCG (s/c cabinet) |  | O | – | – | – | – |  | Pendant du 445200 |
| 445710 | TVA collectée | Passif | PCG |  | O | – | – | – | – |  | Agence héritée de la ligne d'origine |
| 445800 | TVA à régulariser | Actif/Passif | PCG |  | O | – | – | – | – |  |  |
| 448600 | État – charges à payer | Passif | PCG |  | O | – | – | – | – |  | T02 |
| 451000 | Groupe – comptes courants (convention de trésorerie) | Actif/Passif | PCG |  | O | – | – | – | O |  | G04 |
| 451100 | Groupe – intégration fiscale | Actif/Passif | Ext. cabinet |  | O | – | – | – | O |  | G06 |
| 455000 | Associés – comptes courants | Passif | PCG |  | O | – | – | – | – |  |  |
| 457000 | Associés – dividendes à payer | Passif | PCG |  | O | – | – | – | O |  | G05 |
| 462000 | Créances sur cessions d'immobilisations | Actif | PCG |  | O | – | – | – | – |  | I03 |
| 467000 | Autres comptes débiteurs ou créditeurs | Actif/Passif | PCG |  | O | – | – | – | – |  |  |
| 471000 | Compte d'attente | Actif/Passif | PCG |  | O | – | – | – | – |  | Doit être soldé à la clôture (contrôle) |
| 486000 | Charges constatées d'avance | Actif | PCG |  | O | – | – | – | – |  |  |
| 487000 | Produits constatés d'avance | Passif | PCG |  | O | – | – | – | – |  | Encours : contrepartie de 706400 ; forfaits facturés d'avance |
| 491000 | Dépréciations des comptes clients | Actif | PCG |  | O | – | – | – | – |  |  |

### 6.5 Classe 5 – Comptes financiers

| Compte | Libellé | Type | Origine | Nature | Agence | LS | TM | Flux | Interco | Contrôle | Événement / remarque |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 512100 | Banque principale (EUR) | Actif | PCG |  | O | – | – | O | – | Banque ; saisie manuelle bloquée |  |
| 512200 | Banque secondaire (EUR) | Actif | PCG |  | O | – | – | O | – | Banque ; saisie manuelle bloquée |  |
| 512400 | Banque – compte en devises | Actif | PCG |  | O | – | – | O | – | Banque | CHF / USD |
| 530000 | Caisse | Actif | PCG |  | O | – | – | O | – |  |  |
| 580000 | Virements internes | Actif/Passif | PCG |  | O | – | – | – | – |  | Transit entre deux comptes bancaires, doit être soldé |

### 6.6 Classe 6 – Charges

| Compte | Libellé | Type | Origine | Nature | Agence | LS | TM | Flux | Interco | Contrôle | Événement / remarque |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 604000 | Sous-traitance de missions (études et prestations achetées) | Charge | PCG | CA26 | O | O | O | – | O |  | Imputée aux missions |
| 606100 | Fournitures non stockables (énergie, eau) | Charge | PCG | FI11 | O | F | F | – | O |  |  |
| 606400 | Fournitures administratives | Charge | PCG | FI12 | O | F | F | – | O |  |  |
| 606800 | Petit équipement informatique (sous le seuil d'immobilisation) | Charge | PCG | FI10 | O | F | F | – | O |  |  |
| 611000 | Sous-traitance générale | Charge | PCG | CA26 | O | O | O | – | O |  | Imputée aux missions |
| 613200 | Locations immobilières | Charge | PCG | FI11 | O | F | F | – | O |  |  |
| 613500 | Locations mobilières | Charge | PCG | FI12 | O | F | F | – | O |  |  |
| 613520 | Locations et leasing de matériel informatique | Charge | Ext. cabinet | FI10 | O | F | F | – | O |  |  |
| 614000 | Charges locatives et de copropriété | Charge | PCG | FI11 | O | F | F | – | O |  |  |
| 615200 | Entretien et réparations sur biens immobiliers | Charge | PCG | FI11 | O | F | F | – | O |  |  |
| 615610 | Maintenance informatique et logiciels | Charge | Ext. cabinet | FI10 | O | F | F | – | O |  |  |
| 615620 | Maintenance – autres | Charge | Ext. cabinet | FI12 | O | F | F | – | O |  |  |
| 616000 | Primes d'assurances | Charge | PCG | FI17 | O | F | F | – | O |  | Dont RC professionnelle |
| 618100 | Documentation générale | Charge | PCG | FI13 | O | F | F | – | O |  |  |
| 618300 | Documentation technique (bases juridiques et fiscales) | Charge | PCG | FI13 | O | F | F | – | O |  |  |
| 618500 | Frais de colloques, séminaires, conférences | Charge | PCG | FI13 | O | F | F | – | O |  | Formations externes |
| 621100 | Personnel intérimaire | Charge | PCG | FP07 | O | F | F | – | O |  |  |
| 621400 | Personnel détaché ou prêté | Charge | PCG | FP07 | O | F | F | – | O |  |  |
| 622600 | Honoraires | Charge | PCG | FI17 | O | F | F | – | O |  |  |
| 622700 | Frais d'actes et formalités pour le compte de clients | Charge | PCG | CA02 | O | O | O | – | O |  | Imputée aux missions ; refacturée en 708100 (CA50) |
| 622800 | Rémunérations d'intermédiaires – divers | Charge | PCG | FI17 | O | F | F | – | O |  |  |
| 623100 | Annonces et insertions | Charge | PCG | FI25 | O | F | F | – | O |  |  |
| 623400 | Cadeaux à la clientèle | Charge | PCG | FI25 | O | F | F | – | O |  |  |
| 623600 | Catalogues et imprimés | Charge | PCG | FI25 | O | F | F | – | O |  |  |
| 625110 | Déplacements – missions clients | Charge | Ext. cabinet | CA02 | O | O | O | – | O |  | Imputée aux missions |
| 625120 | Déplacements – internes | Charge | Ext. cabinet | PR09 | O | F | F | – | O |  |  |
| 625700 | Réceptions | Charge | PCG | FI25 | O | F | F | – | O |  |  |
| 626100 | Frais postaux et d'affranchissement | Charge | PCG (s/c cabinet) | FI12 | O | F | F | – | O |  |  |
| 626200 | Télécommunications | Charge | PCG (s/c cabinet) | FI10 | O | F | F | – | O |  |  |
| 627000 | Services bancaires et assimilés | Charge | PCG | FI17 | O | F | F | – | O |  |  |
| 628100 | Concours divers (cotisations professionnelles) | Charge | PCG | FI17 | O | F | F | – | O |  | Ordre des experts-comptables, CRCC |
| 631100 | Taxe sur les salaires | Charge | PCG | FI14 | O | – | – | – | O |  |  |
| 633300 | Participation à la formation professionnelle continue | Charge | PCG | FI14 | O | – | – | – | O |  | Taxe formation : FI14 (ou FI13 ?) |
| 635110 | Cotisation foncière des entreprises (CFE) | Charge | PCG | FI14 | O | F | F | – | O |  |  |
| 635120 | Cotisation sur la valeur ajoutée des entreprises (CVAE) | Charge | PCG | FI14 | O | F | F | – | O |  | T02 |
| 637800 | Taxes diverses | Charge | PCG | FI14 | O | F | F | – | O |  |  |
| 641100 | Salaires – personnel de production | Charge | Ext. cabinet | FP04 | O | – | – | – | O |  | Agence seule |
| 641110 | Congés payés – personnel de production | Charge | Ext. cabinet | FP04 | O | – | – | – | O |  | Agence seule |
| 641120 | Primes et gratifications – personnel de production | Charge | Ext. cabinet | FP04 | O | – | – | – | O |  | Agence seule |
| 641500 | Salaires – personnel administratif | Charge | Ext. cabinet | FP05 | O | – | – | – | O |  | Agence seule (SIEGE pour les fonctions centrales) |
| 641510 | Congés payés – personnel administratif | Charge | Ext. cabinet | FP05 | O | – | – | – | O |  | Agence seule |
| 641520 | Primes et gratifications – personnel administratif | Charge | Ext. cabinet | FP05 | O | – | – | – | O |  | Agence seule |
| 645100 | Cotisations URSSAF – production | Charge | Ext. cabinet | FP06 | O | – | – | – | O |  | Agence seule |
| 645110 | Cotisations retraite – production | Charge | Ext. cabinet | FP06 | O | – | – | – | O |  | Agence seule |
| 645120 | Cotisations assurance chômage – production | Charge | Ext. cabinet | FP06 | O | – | – | – | O |  | Agence seule |
| 645500 | Cotisations URSSAF – administratif | Charge | Ext. cabinet | FP08 | O | – | – | – | O |  | Agence seule |
| 645510 | Cotisations retraite – administratif | Charge | Ext. cabinet | FP08 | O | – | – | – | O |  | Agence seule |
| 645520 | Cotisations assurance chômage – administratif | Charge | Ext. cabinet | FP08 | O | – | – | – | O |  | Agence seule |
| 647500 | Médecine du travail | Charge | PCG | FP08 | O | – | – | – | O |  | Agence seule ; FP08 par défaut (à valider) |
| 648000 | Autres charges de personnel (titres-restaurant…) | Charge | PCG | FP05 | O | – | – | – | O |  | Agence seule ; FP05 par défaut (à valider) |
| 651000 | Redevances pour licences et logiciels (SaaS) | Charge | PCG | FI10 | O | F | F | – | O |  |  |
| 651200 | Redevance de réseau (marque) | Charge | Ext. cabinet | PR08 | O | – | – | – | O |  | Redevance IEO |
| 653000 | Rémunérations des associés et mandataires sociaux | Charge | PCG | FP31 | O | – | – | – | O |  | Agence seule |
| 654000 | Pertes sur créances irrécouvrables | Charge | PCG | PR16 | O | F | F | – | O |  |  |
| 658000 | Pénalités et autres charges | Charge | PCG | FI17 | O | F | F | – | O |  |  |
| 661100 | Intérêts des emprunts | Charge | PCG | EX18 | O | – | – | – | O |  |  |
| 661500 | Intérêts des comptes courants | Charge | PCG | EX18 | O | – | – | – | O |  | G04 |
| 665000 | Escomptes accordés | Charge | PCG | EX18 | O | – | – | – | O |  |  |
| 666000 | Pertes de change financières | Charge | PCG | EX18 | O | – | – | – | O |  |  |
| 672000 | Charges sur exercices antérieurs | Charge | PCG | EX19 | O | – | – | – | O |  |  |
| 675000 | Valeurs comptables des éléments d'actif cédés | Charge | PCG | EX19 | O | – | – | – | O |  | I03 |
| 678000 | Autres charges exceptionnelles | Charge | PCG | EX19 | O | – | – | – | O |  |  |
| 681110 | Dotations aux amortissements des immobilisations incorporelles | Charge | PCG | AM01 | O | – | – | – | O |  | Agence de l'immobilisation |
| 681120 | Dotations aux amortissements des immobilisations corporelles | Charge | PCG | AM01 | O | – | – | – | O |  | Agence de l'immobilisation |
| 681500 | Dotations aux provisions d'exploitation | Charge | PCG | AM01 | O | F | F | – | O |  | Provisions d'exploitation (hors créances) : AM01 (à valider) |
| 681740 | Dotations aux dépréciations des créances | Charge | PCG | PR16 | O | F | F | – | O |  |  |
| 691000 | Participation des salariés aux résultats | Charge | PCG | FP28 | O | – | – | – | O |  | Agence seule |
| 695100 | Impôt sur les bénéfices | Charge | PCG | IS20 | O | – | – | – | O |  |  |
| 695200 | Charge ou produit d'intégration fiscale | Charge | Ext. cabinet | IS20 | O | – | – | – | O |  | G06 |

### 6.7 Classe 7 – Produits

| Compte | Libellé | Type | Origine | Nature | Agence | LS | TM | Flux | Interco | Contrôle | Événement / remarque |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 706100 | Honoraires récurrents | Produit | Ext. cabinet | CA01 | O | O≠AT | O | – | O |  | Forfaits et missions récurrentes |
| 706300 | Honoraires – factures à établir (FAE) | Produit | Ext. cabinet | CA27 | O | O≠AT | O | – | O |  | Encours : contrepartie 418200 ; extourné à l'ouverture de la période suivante |
| 706400 | Honoraires – produits constatés d'avance (PCA) | Produit | Ext. cabinet | CA27 | O | O≠AT | O | – | O |  | Encours : contrepartie 487000 ; extourné à l'ouverture de la période suivante |
| 706500 | Honoraires exceptionnels | Produit | Ext. cabinet | CA23 | O | O≠AT | O | – | O |  | Missions ponctuelles |
| 706600 | Honoraires – sous-traitance vendue | Produit | Ext. cabinet | CA24 | O | O≠AT | O | – | O |  | Missions réalisées pour un confrère |
| 708100 | Débours refacturés | Produit | Ext. cabinet | CA50 | O | O | F | – | O |  | Pendant du 622700 |
| 708400 | Mise à disposition de personnel intragroupe | Produit | PCG | FP07 | O | O | F | – | O |  | G03 |
| 708800 | Refacturations intragroupe | Produit | Ext. cabinet | FI17 | O | AT | – | – | O |  | Frais de structure refacturés aux autres entités, présentés en moins des frais généraux |
| 709000 | Rabais, remises et ristournes accordés | Produit | PCG | CA01 | O | O≠AT | O | – | O |  | Avoirs commerciaux |
| 721000 | Production immobilisée – immobilisations incorporelles | Produit | PCG | CA51 | O | AT | – | – | O |  | Logiciels développés en interne |
| 741000 | Subventions d'exploitation | Produit | PCG | EX19 | O | AT | – | – | O |  | Aucune nature d'exploitation adaptée : EX19 par défaut (à valider) |
| 758000 | Indemnités et autres produits | Produit | PCG | FI17 | O | AT | – | – | O |  | Aucune nature dédiée : FI17 en diminution (à valider) |
| 761100 | Produits de participations (dividendes reçus) | Produit | PCG | EX18 | O | AT | – | – | O |  | G05 |
| 763000 | Revenus des autres créances (intérêts de comptes courants) | Produit | PCG | EX18 | O | AT | – | – | O |  | G04 |
| 763800 | Pénalités et indemnités de retard facturées | Produit | Ext. cabinet | EX18 | O | AT | – | – | O |  | V13 |
| 764000 | Revenus des valeurs mobilières de placement | Produit | PCG | EX18 | O | AT | – | – | O |  |  |
| 765000 | Escomptes obtenus | Produit | PCG | EX18 | O | AT | – | – | O |  |  |
| 766000 | Gains de change financiers | Produit | PCG | EX18 | O | AT | – | – | O |  |  |
| 768000 | Autres produits financiers | Produit | PCG | EX18 | O | AT | – | – | O |  |  |
| 772000 | Produits sur exercices antérieurs | Produit | PCG | EX19 | O | AT | – | – | O |  |  |
| 775000 | Produits des cessions d'éléments d'actif | Produit | PCG | EX19 | O | AT | – | – | O |  | I03 |
| 778000 | Autres produits exceptionnels | Produit | PCG | EX19 | O | AT | – | – | O |  |  |
| 781500 | Reprises sur provisions d'exploitation | Produit | PCG | AM01 | O | AT | – | – | O |  | Présentées en net des dotations |
| 781740 | Reprises sur dépréciations des créances | Produit | PCG | PR16 | O | AT | – | – | O |  | Présentées en net des dotations |

### 6.8 Classe 8 – Comptes statistiques (hors états financiers)

| Compte | Libellé | Type | Origine | Nature | Agence | LS | TM | Flux | Interco | Contrôle | Événement / remarque |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 860100 | Heures facturables sur missions clients | Statistique | Fictif cl. 8 | HE01 | O | O≠AT | O | – | O |  | H01 |
| 860200 | Heures non facturables (temps interne) | Statistique | Fictif cl. 8 | HE02 | O | O | O | – | O |  | H01 |
| 860300 | Absences (congés, RTT, jours fériés) | Statistique | Fictif cl. 8 | HE03 | O | – | – | – | O |  | H01 |
| 861000 | Boni de mission | Statistique | Fictif cl. 8 | HE04 | O | O≠AT | O | – | O |  | C07 |
| 862000 | Mali de mission | Statistique | Fictif cl. 8 | HE04 | O | O≠AT | O | – | O |  | C07 |
| 869000 | Contrepartie des heures | Statistique | Fictif cl. 8 |  | O | O | O | – | O |  | H01 |
| 869100 | Contrepartie des boni et mali | Statistique | Fictif cl. 8 |  | O | O | O | – | O |  | C07 |

Total : 168 comptes principaux.

## 7. Suivi des temps et boni/mali (classe 8)

Chaque ligne de feuille de temps (un collaborateur, un jour, une mission) génère une écriture statistique : débit 860100, 860200 ou 860300, crédit 869000. Elle est valorisée au **taux de vente** de la fonction (au coût horaire pour le personnel administratif), avec Quantity = heures, Worker = matricule, ProjId = mission, et les axes Agence, Type de mission, Ligne de service et Interco de la mission. Les boni/mali constatés à chaque revue semestrielle (décembre et juin) passent en 861000 / 862000, contrepartie 869100.

Codes de temps internes (missions internes sans client) :

| Code | Libellé | Compte | Type de mission |
|---|---|---|---|
| INT-ABS-CP | Congés payés | 860300 | — |
| INT-ABS-RTT | RTT | 860300 | — |
| INT-ABS-FER | Jours fériés | 860300 | — |
| INT-ABS-AUT | Autres absences (maladie, événements familiaux) | 860300 | — |
| INT-FORM | Formation | 860200 | <LS>_GEN |
| INT-SEMI | Séminaires et événements du cabinet | 860200 | ST_STR |
| INT-ECOLE | Temps en école (alternants) | 860200 | <LS>_GEN |
| INT-ADM | Administratif interne (réunions, outils) | 860200 | <LS>_GEN |
| INT-COM | Développement commercial (propositions, rendez-vous) | 860200 | <LS>_GEN |
| INT-INTER | Intercontrat (sans mission) | 860200 | <LS>_GEN |
| INT-SUP | Fonctions support (personnel administratif) | 860200 | ST_STR |

Matricule collaborateur : 4 premières lettres du nom + 2 premières lettres du prénom + incrément sur 2 chiffres à partir de 00 (01 pour le premier homonyme).

## 8. Exigences de contrôle issues de la revue d'audit

La revue de type commissariat aux comptes du jeu simulé a montré que la plupart des anomalies auraient été évitées par le paramétrage. Les exigences suivantes sont à intégrer à la spécification.

| Réf. | Exigence | Équivalent D365 |
|---|---|---|
| CTL-01 | Les combinaisons de dimensions interdites sont refusées à la saisie (agence d'une autre entité, ligne de service incohérente avec le type de mission, axe obligatoire manquant) | Structures de compte, règles avancées, dimensions dérivées |
| CTL-02 | Les journaux d'OD sont soumis à approbation et ne peuvent pas mouvementer les comptes bancaires ; une pièce justificative est obligatoire | Workflow de journal, restrictions de comptes, gestion des documents |
| CTL-03 | Aucune écriture dans une période close ; réouverture réservée à un rôle de clôture | Statuts de période du calendrier fiscal |
| CTL-04 | Refus des factures fournisseurs en double (fournisseur, numéro, montant) | Contrôle des numéros de facture utilisés |
| CTL-05 | Les écritures d'encours (418200, 487000, 706300, 706400) ont une date d'extourne obligatoire | Écritures d'extourne |
| CTL-06 | Les comptes 471000 et 580000 doivent être soldés à la clôture | Contrôle de clôture |
| CTL-07 | Les comptes collectifs et bancaires refusent la saisie manuelle | « Ne pas autoriser la saisie manuelle » |
| CTL-08 | Les rejets de prélèvement rouvrent et relettrent la facture d'origine | Traitement des paiements retournés |
| CTL-09 | Les comptes de banque en devise sont réévalués chaque fin de mois | Réévaluation des devises |
| CTL-10 | La classe 8 et la nature HE sont exclues de tout état financier | Exclusion dans les définitions de rapports financiers |

Comptes à utiliser effectivement (absents ou vides dans la simulation, relevés par l'audit) : 428200 et 438200 (dette de congés payés), 153000 (indemnités de fin de carrière), 151100 (litiges), 261000 (titres de participation des filiales et de FR02), 444100 (acomptes d'IS), 457000 (dividendes à payer).

## 9. Points ouverts

1. Regroupement des natures PR08 (redevance réseau), PR09 (déplacements hors clientèle) et PR16 (dépréciation des créances) : à rattacher à une rubrique 1 à 6.
2. 633300 (taxe formation) : FI14 ou FI13 ?
3. 647500 et 648000 : natures FP08 et FP05 retenues par défaut, à valider.
4. 681500 (provisions d'exploitation hors créances) : AM01 retenu, à valider.
5. 741000 et 758000 : pas de nature dédiée (EX19 et FI17 en diminution par défaut), à valider.
6. Participation des salariés (691000, 428400) : à limiter aux entités françaises.
7. Faut-il une dimension « Mission » (ProjId) dans la structure de compte, ou la garder comme attribut de sous-ledger ? La simulation la garde en attribut, ce qui limite le nombre de combinaisons.
8. Spécificités locales (Belgique, Luxembourg, Suisse) : plans de comptes légaux locaux à produire par table de correspondance plutôt que par comptes dédiés.
