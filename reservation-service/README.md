# Service réservation
Référent : Alexandre FABRE

## Authentification et autorisations

Les routes métier exigent un JWT Bearer émis par `auth-service`; `/sante` reste publique.
Le service de réservation vérifie la signature RS256 à partir du JWKS, ainsi que `kid`,
`iss`, `aud` et `exp`. La clé JWKS est mise en cache et rechargée lorsqu'un `kid` inconnu
est reçu.

La configuration se fait par variables d'environnement :

- `AUTH_JWKS_URL` : URL du JWKS (`http://auth-service:3001/.well-known/jwks.json` dans Compose).
- `AUTH_ISSUER` : émetteur attendu (`http://localhost:3001` par défaut).
- `AUTH_AUDIENCE` : audience attendue (`reservation-service` par défaut).

Un membre ne peut créer une réservation qu'en son propre nom, ni consulter ou annuler une
réservation dont il n'est pas propriétaire. Un administrateur (`role=admin`) peut effectuer
ces opérations pour tout membre. Une identité absente ou invalide renvoie `401` avec
`WWW-Authenticate: Bearer`; un demandeur authentifié sans droit renvoie `403`.