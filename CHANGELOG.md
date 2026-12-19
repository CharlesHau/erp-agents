# Changelog

Format : [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/).

## [Non publié]

### Ajouté

- Environnement GitHub Codespaces prêt à l'emploi (base, migrations, démonstration, API, page `/docs`) et scénario d'essai pas à pas dans le README (T-014).
- Provenance de chaque dimension d'une ligne (`ENTERED`, `DERIVED`, `DEFAULT`, `FIXED`) (T-014).
- Groupe de pièce attribué automatiquement aux lignes saisies sans groupe, selon le principe « nouvelle pièce quand la précédente est équilibrée » (T-014).
- L'application démarre et expose un contrôle de santé (`GET /health`) qui indique si la base de données répond.
- Format unique des erreurs de règles de gestion : chaque erreur porte un code `RG-xx`, un message et le champ concerné, et plusieurs erreurs peuvent être renvoyées d'un coup.
- Arrondi des montants au demi supérieur (arrondi « half up »), y compris pour les montants négatifs.
- Migrations de base de données gérées par Alembic, réversibles.
- Tests automatiques exécutables en local et lancés à chaque envoi sur GitHub.
- Gestion des devises : création, consultation et modification du libellé, avec code ISO à 3 lettres et nombre de décimales (0 à 6).
- Saisie des taux de change datés entre deux devises, avec un type de taux (`DEFAULT` par défaut).
- Recherche du taux applicable à une date : taux direct, à défaut taux inverse calculé, sinon refus (RG-05).
- Codes d'erreur homogènes pour les référentiels : doublon (`REF-DUPLICATE`), devise inconnue (`REF-UNKNOWN`), donnée invalide (`REF-INVALID`), élément introuvable (`REF-NOT-FOUND`).
- Gestion des entités juridiques : création, consultation, liste (filtrable par statut actif/inactif) et modification du libellé, du pays et de l'activation, avec un code, un pays et une devise comptable.
- La devise comptable d'une entité ne peut plus être changée après sa création.
- Une devise utilisée par une entité ne peut pas être supprimée.
- Calendrier fiscal et exercices de 12 mois, commençant le 1er d'un mois, générés automatiquement : période d'ouverture, 12 périodes mensuelles, période de clôture.
- Statut des périodes par entité : ouverte, en attente, fermée.
- Contrôle « date comptabilisable » pour une entité : la date doit tomber dans une période ouverte de l'entité (RG-03, RG-12).
- Plan de comptes du groupe chargé depuis le référentiel : 168 comptes et 40 natures de reporting. Le chargement peut être relancé sans créer de doublon.
- Contrôles à la création d'un compte : nature de reporting obligatoire sur les charges et les produits, interdite au bilan, natures HE réservées aux comptes statistiques (classe 8).
- Paramètres comptables par entité : chaque entité est rattachée à un plan de comptes et à un calendrier fiscal. Ces deux choix ne sont pas modifiables une fois saisis.
- Saisie manuelle paramétrable compte par compte : un compte bloqué ne pourra être mouvementé que par un module auxiliaire (clients, fournisseurs, immobilisations, banque, missions). Le rechargement du référentiel conserve ce paramétrage et signale les écarts.
- Six dimensions financières (agence, nature de reporting, type de mission, ligne de service, nature de flux, interco) et leurs valeurs, chargées depuis le référentiel.
- Entités autorisées par valeur de dimension : une agence ou un code Interco se crée toujours avec ses entités autorisées.
- Structure de compte : une règle d'axe par compte et par dimension (obligatoire, facultatif, interdit, fixé, dérivé), consultable par l'API.
- Impossible de désactiver une valeur dont dépend le paramétrage (règle d'axe, valeur dérivée, valeur par défaut).
- Contrôle des combinaisons de dimensions : pour un compte et une entité, le système applique les règles d'axes du compte, dérive la nature de reporting et la ligne de service, renseigne l'Interco `999` par défaut et refuse les valeurs non autorisées pour l'entité.
- Toutes les erreurs d'une combinaison sont renvoyées d'un coup, chacune avec son code de règle et le champ concerné.
- Les combinaisons validées sont enregistrées une seule fois, réutilisées, et ne peuvent plus être modifiées ni supprimées.
- Validation à blanc d'une combinaison, sans rien enregistrer (`dry_run`).
- Valeur saisie automatiquement par défaut, paramétrable par compte et par dimension, imposée ou modifiable.
- La nature de reporting est toujours remplie automatiquement dès la saisie du compte ; elle peut être rendue modifiable compte par compte, dans la limite des natures du même regroupement.
- Un défaut non autorisé pour une entité est ignoré pour celle-ci : l'utilisateur saisit alors une valeur de son entité.
- Séquences de numérotation par entité : préfixe, nombre de chiffres, prochain numéro ; numéros attribués sans trou, seulement quand l'opération est validée.
- Noms de journaux par entité (journal général), rattachés à une séquence de pièces.
- Séquence des numéros de journal paramétrable dans les paramètres comptables de l'entité.
- Saisie du journal général en brouillon : création d'un journal numéroté automatiquement (par exemple `J-000001`), puis ajout, modification et suppression de ses lignes tant qu'il n'est pas validé.
- Contrôle de chaque ligne dès la saisie : combinaison de dimensions, refus d'un compte à saisie manuelle bloquée, débit ou crédit strictement positif, nombre de décimales de la devise, date d'extourne exigée pour les comptes d'encours. Toutes les erreurs d'une ligne sont renvoyées d'un coup.
- Récapitulatif débit / crédit / écart par pièce et par devise, à titre indicatif (l'équilibre est contrôlé à la validation).
- Validation des journaux en écritures comptables définitives : un journal validé ne peut plus être modifié. Tout ou rien : si une pièce est refusée, rien n'est validé et toutes les erreurs sont renvoyées d'un coup.
- Numéros de document automatiques, attribués par le nom de journal à la validation (par exemple `OD00001`, `MFA00001`). Le format est paramétrable, et la séquence peut être continue ou non. La date du document est la date comptable saisie.
- Une pièce par regroupement de lignes du brouillon, avec sa date comptable unique.
- Contrôles à la validation : entité active, période ouverte, conversion de devise, équilibre de chaque pièce, classe 8 équilibrée à part, une seule date par pièce.
- Validation à blanc : affiche les pièces qui seraient créées, avec leur numéro prévisionnel, sans rien enregistrer ni consommer de numéro.
- Écritures validées non modifiables en base, y compris le journal validé et ses lignes.
- Un compte qui a des écritures validées ne peut plus changer de type ni de nature de reporting au rechargement du référentiel.
- Contre-passation d'une pièce validée : la pièce est corrigée par une pièce inverse liée à l'originale, au même taux de change. Une pièce ne peut être contre-passée qu'une seule fois, et une contre-passation ne peut pas être contre-passée.
- Extourne automatique des écritures d'encours à leur date d'extourne. La relance ne crée aucun doublon ; une période fermée ne bloque que l'extourne concernée, les autres passent.
- Une pièce ne peut porter qu'une seule date d'extourne : à la validation, ses lignes sont toutes sans date d'extourne ou toutes à la même date (RG-22).
- La lecture d'une pièce indique la pièce qui la contre-passe, ou la pièce qu'elle contre-passe.
- Chargement complet du paramétrage en une seule commande (`python scripts/bootstrap.py`) : devises, entités, plan de comptes, calendrier, ledgers, exercices, dimensions, séquences et noms de journaux. La commande peut être relancée sans effet de bord, et en cas d'erreur rien n'est écrit.
- Jeu de données de démonstration (`python scripts/bootstrap.py --demo`) : taux de change fictifs et pièces validées de juillet et août 2026 pour FR01, BE01, LU01 et CH01, avec une pièce en EUR convertie en CHF, une extourne à date et une contre-passation. Les descriptions sont préfixées `[DEMO]`. La démonstration refuse de s'exécuter sur des entités qui contiennent déjà des journaux réels.
- Un compte retiré du référentiel est désactivé et non supprimé : il reste consultable avec ses écritures. Un chargement qui désactiverait plus de 10 % des comptes actifs est refusé, sauf option explicite.
- Un ledger ne peut pas être rattaché à un plan de comptes vide.

### Modifié

- Les statuts de période ne sont créés qu'avec les paramètres comptables de l'entité, et seulement pour le calendrier de celle-ci. Créer une entité ne crée plus de statut de période : ils apparaissent à la création de ses paramètres comptables, avec la période en attente.
- Une entité sans paramètres comptables ne peut rien comptabiliser (RG-03).
- Une requête de règle d'axe avec un compte, un plan ou une dimension inconnus dans l'adresse renvoie « introuvable » (404).
- Le chargement du référentiel passe par `scripts/bootstrap.py` : les anciens scripts `load_chart_of_accounts.py` et `load_financial_dimensions.py` sont supprimés.
