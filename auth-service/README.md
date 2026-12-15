# Service d'authentification
Référent : Yve WABET ONGKAM

## Connexion et clés JWT

`POST /auth/connexion` vérifie le mot de passe avec Argon2 et renvoie un JWT d'accès RS256 de
15 minutes ainsi qu'un refresh token opaque. L'e-mail inconnu et le mot de passe incorrect
produisent tous deux la même erreur `401`. Seule l'empreinte SHA-256 du refresh token est
enregistrée.

Les refresh tokens expirent après 30 jours. `POST /auth/rafraichir` marque le token présenté
comme utilisé et délivre un successeur dans la même famille. Une réutilisation révoque toute
la famille; `POST /auth/deconnexion` la révoque également. Les changements de famille et de
token sont verrouillés transactionnellement, afin qu'une seule rotation concurrente réussisse.
La table conserve l'identifiant, la famille, l'utilisateur, l'empreinte, l'expiration et les
dates d'utilisation et de révocation.

La paire RSA est générée en mémoire à la création du service et n'est pas persistée : chaque
redémarrage entraîne donc un nouveau `kid`. La clé publique active est exposée par
`GET /.well-known/jwks.json`. Les vérificateurs JWT doivent mettre à jour leur JWKS et, lorsqu'un
JWT arrive avec un `kid` absent de leur cache, recharger le document JWKS avant de rejeter le
jeton.

Les claims sont `sub`, `iss`, `aud`, `iat`, `exp` et `role`. L'émetteur et l'audience se règlent
avec `JWT_ISSUER` et `JWT_AUDIENCE` (par défaut `http://localhost:3001` et
`reservation-service`).

## Limitation de débit

`POST /auth/connexion` est limité à 5 requêtes par minute et par adresse IP, avec une fenêtre
fixe atomique dans Redis. Chaque réponse de cette route inclut `RateLimit-Limit` et
`RateLimit-Remaining`; après la limite, le service renvoie un Problem Details `429` et
`Retry-After`. Redis est configuré par `REDIS_URL`; `/sante`, la documentation et le JWKS ne sont
pas limités. Si Redis devient indisponible, la route échoue explicitement avec `503`.

 Le test d'intégration PostgreSQL peut
être lancé avec `AUTH_TEST_DATABASE_URL=postgresql://.../auth`.

Le scénario Bruno qui couvre connexion, appel protégé, rotation et détection du rejeu est décrit
dans [`bruno/refresh-token-replay`](bruno/refresh-token-replay/README.md).
