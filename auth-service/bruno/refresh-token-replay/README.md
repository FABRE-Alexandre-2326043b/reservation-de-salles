# Scénario de rejeu d'un refresh token

Prérequis : depuis la racine du dépôt, démarrer les services et PostgreSQL avec Docker Compose
et appliquer les migrations si la base est déjà initialisée :

```powershell
docker compose up -d --build
Set-Location auth-service\bruno\refresh-token-replay
bru run . --env Local
```

La même collection peut être ouverte dans l'application Bruno depuis ce dossier.

La collection inscrit un compte membre avec une adresse e-mail unique à chaque exécution,
se connecte, appelle `GET /salles` avec le JWT, puis :

1. fait tourner le refresh token initial ;
2. rejoue l'ancien token et attend `401` ;
3. présente le successeur encore légitime avant le rejeu, désormais révoqué avec sa famille,
   et attend également `401`.

Le mot de passe de l'environnement `Local` est un secret de démonstration réservé à cet essai,
pas un identifiant réutilisable en production.
