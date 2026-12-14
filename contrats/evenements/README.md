# Contrats d'événements

Chaque événement est versionné indépendamment de l'API HTTP. Le schéma décrit le corps JSON;
le manifeste YAML décrit les exchanges, clés de routage, files et propriétés AMQP.

## `ReservationConfirmee` v1

- Corps : [`reservation-confirmee.v1.schema.json`](./reservation-confirmee.v1.schema.json)
- Topologie et politique de retry : [`reservation-confirmee.v1.yaml`](./reservation-confirmee.v1.yaml)

Le consommateur reçoit dans le corps les identifiants, le nom de la salle et le créneau afin
d'agir sans relire la réservation via l'API. Les dates sont des chaînes ISO 8601 avec fuseau.
Le `message_id` AMQP reprend `id_evenement`; `x-schema-version` identifie la version du corps.

Les quatre files de retry ont des TTL de 1, 2, 4 et 8 secondes et redirigent ensuite vers
l'exchange de publication avec la même clé de routage. L'en-tête `x-retry-count` commence à 0 :
il y a au plus cinq traitements, dont quatre retries. Après l'échec du cinquième traitement, le
consommateur rejette le message sans requeue vers l'exchange et la file de rejet. Les messages
invalides sont envoyés directement en rejet sans retry. `x-death` est géré par RabbitMQ et ne
doit pas être défini par le producteur.

## `ReservationSupprimee` v1

- Corps : [`reservation-supprimee.v1.schema.json`](./reservation-supprimee.v1.schema.json)
- Topologie et politique de retry : [`reservation-supprimee.v1.yaml`](./reservation-supprimee.v1.yaml)

Cet événement est publié après la suppression réussie de la réservation. Il utilise le même
exchange de publication, les mêmes délais de retry et la même file de rejet que
`ReservationConfirmee`, avec une clé de routage, une file de consommation et des files TTL propres.
Le worker valide le corps avec ce schéma avant de lancer son traitement idempotent.
