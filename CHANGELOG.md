# Changelog

Format : [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/).

## [Non publié]

### Ajouté

- L'application démarre et expose un contrôle de santé (`GET /health`) qui indique si la base de données répond.
- Format unique des erreurs de règles de gestion : chaque erreur porte un code `RG-xx`, un message et le champ concerné, et plusieurs erreurs peuvent être renvoyées d'un coup.
- Arrondi des montants au demi supérieur (arrondi « half up »), y compris pour les montants négatifs.
- Migrations de base de données gérées par Alembic, réversibles.
- Tests automatiques exécutables en local et lancés à chaque envoi sur GitHub.
