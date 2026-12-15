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

## Limitation de débit

Les routes métier sont limitées à 100 requêtes par minute et par adresse IP par une fenêtre fixe
atomique dans Redis (`REDIS_URL`). Les réponses de ces routes incluent `RateLimit-Limit` et
`RateLimit-Remaining`; au-delà du seuil, l'API renvoie un Problem Details `429` et `Retry-After`.
`/sante` et les routes de documentation ne sont pas limitées. Si Redis est indisponible, l'API
renvoie `503` plutôt que de désactiver silencieusement le contrôle.
La limite peut être surchargée temporairement par `RESERVATION_API_RATE_LIMIT` (défaut : `100`).

## Cache du détail des réservations

`GET /reservations/{reservationId}` utilise un cache-aside Redis de 30 secondes. Les écritures
et suppressions d'une réservation invalident son entrée. Le cache est activé par défaut et peut
être désactivé pour une mesure comparative avec `RESERVATION_CACHE_ENABLED=false`.
La réponse porte un ETag calculé sur son JSON et `Cache-Control: no-cache` : un
`If-None-Match` correspondant reçoit `304` sans corps.

## Publication des événements

Après l'enregistrement réussi d'une réservation, le service publie `ReservationConfirmee` sur
l'exchange RabbitMQ durable `reservation.events`. Le message JSON est persistant et reprend
l'identifiant de l'événement dans `message_id`; le service attend la confirmation du broker
avant de terminer la requête. La topologie et le schéma versionné sont décrits dans
[`../contrats/evenements/`](../contrats/evenements/). Le publieur se connecte au démarrage via
`AMQP_URL` et ferme sa connexion à l'arrêt.

Le consommateur tourne comme service Compose séparé : `docker compose logs -f worker` affiche
les événements traités, les échecs simulés et les retries. Il valide chaque corps avec le schéma
JSON avant le cas d'usage de notification; un corps invalide part directement en DLQ. Les
échecs de notification ont au plus cinq essais, avec des files TTL de 1, 2, 4 et 8 secondes.
Le taux d'échec simulé se règle via `NOTIFICATION_FAILURE_RATE` (0 à 1, valeur Compose `0.3`).
Le worker consulte `evenements_traites` avant l'effet et inscrit l'identifiant seulement après
son succès; un message rejoué après succès n'émet donc pas une seconde notification. Si l'effet
échoue, l'identifiant reste absent et le retry peut le rejouer.

La publication actuelle n'est pas atomique avec l'enregistrement PostgreSQL de la réservation :
si RabbitMQ est indisponible après le commit de la réservation et avant l'acceptation du message,
la réservation existe mais son événement peut manquer. Une outbox corrigerait ce cas en insérant
l'événement dans une table PostgreSQL dans la même transaction que la réservation; un publieur
séparé transmettrait ensuite les lignes en attente à RabbitMQ et les marquerait publiées après
confirmation. Le registre traite les redélivraisons séquentielles, mais l'effet externe et son
marquage PostgreSQL ne forment pas une transaction commune : un arrêt juste après la notification
et avant le marquage peut encore provoquer un doublon. Une notification réellement idempotente
doit donc également utiliser `id_evenement` comme clé de déduplication chez son destinataire.