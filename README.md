# Starter Python - projet fil rouge

Point de départ du projet : deux microservices (`auth-service`, `metier-service`), PostgreSQL,
RabbitMQ et Redis sous Docker Compose. Renommez `metoer-service` d'après votre sujet (dossier, paquet
`src/metier`, `pyproject.toml`, `compose.yaml`).

## Prérequis

Python 3.13 ou plus, uv, Docker et Docker Compose, Git, Node.js (pour le lint du contrat via npx) ; la chaîne d'outils du langage de votre service métier.

## Démarrer

```bash
git init && git add -A && git commit -m "chore: starter"
(cd auth-service && uv sync)
(cd reservation-service && uv sync)
docker compose up -d --build
curl http://localhost:3000/sante          # {"statut":"ok"}
open http://localhost:3000/docs           # Swagger UI du contrat openapi.yaml
```

## Commandes (dans chaque service)

| Commande | Rôle |
|---|---|
| `uv run pytest tests/unit tests/http` | tests unitaires et HTTP (sans base de données) |
| `uv run pytest tests/integration` | tests des adapters contre PostgreSQL, RabbitMQ et Redis (`docker compose up -d postgres rabbitmq redis`) |
| `uv run lint-imports` | vérifie la règle de dépendance entre couches (import-linter) |
| `npx @redocly/cli lint --config ../redocly.yaml openapi.yaml` | vérifie le contrat OpenAPI |
| `uv run uvicorn <paquet>.main:app --reload` | lance le service en local |

## Organisation du code

```
<service>/src/<paquet>/
  domain/          entités, value objects, erreurs métier : aucun import technique
  application/     cas d'usage et ports (Protocol) dont ils ont besoin
  infrastructure/  adapters : implémentations des ports (HTTP, PostgreSQL, RabbitMQ, Redis...)
  main.py          composition root : point d'assemblage du service
<service>/tests/
  unit/            domaine et cas d'usage, avec doublures (unit/doublures.py)
  http/            adapter HTTP via httpx.ASGITransport, sans base
  integration/     adapters contre les vrais PostgreSQL, RabbitMQ et Redis
```

Les dépendances vont de `infrastructure` vers `application` vers `domain`, jamais l'inverse.
Les ressources asynchrones (pool asyncpg, connexion RabbitMQ) s'ouvrent au démarrage du serveur
(lifespan FastAPI), jamais à l'import d'un module.

## Système polyglotte et contrat d'intégration

Votre système compte **au moins deux langages**. `auth-service` reste en Python (celui de ce
starter) ; le service métier et le worker sont dans le langage de votre choix, validé en
séance 1 ; si le service métier est aussi en Python, le worker est dans un autre langage. Les services ne partagent que des contrats : HTTP décrit par OpenAPI, JWT (JSON Web
Token) vérifié par JWKS (JSON Web Key Set), événements RabbitMQ décrits par un schéma JSON.

Un service, quel que soit son langage, s'intègre au système s'il respecte ce contrat :

| Élément | Valeur dans `compose.yaml` | À partir de |
|---|---|---|
| Image | construite par le `Dockerfile` du dossier du service | TP-02 |
| Port | écoute sur `3000` dans le conteneur ; `GET /sante` répond `200` | TP-02 |
| `DATABASE_URL` | `postgres://app:app@postgres:5432/reservation` (schéma : `db/schema.sql`) | TP-02 |
| `JWKS_URL`, `JWT_ISSUER`, `JWT_AUDIENCE` | `http://auth-service:3001/.well-known/jwks.json`, émetteur et audience choisis au TP-04 | TP-04 |
| `AMQP_URL` | `amqp://guest:guest@rabbitmq:5672/` | TP-05 |
| `REDIS_URL` | `redis://redis:6379` | TP-06 |

Pour écrire le service métier dans un autre langage : remplacez le contenu du dossier
`reservation-service` par votre projet (avec son `Dockerfile`), gardez les variables
ci-dessus (et le nom du service dans `compose.yaml`, s'il est renommé). Vous fournissez vous-mêmes l'outillage équivalent
de votre langage : tests unitaires, test automatisé de la règle de dépendance, validation
par schémas, bibliothèque JWT capable de lire un JWKS, client PostgreSQL, client RabbitMQ,
client Redis. Le lint du contrat OpenAPI reste celui de ce starter
(`npx @redocly/cli lint`, ou l'image Docker `redocly/cli`).

Le `reservation-service` de ce starter sert aux groupes dont le service métier est en Python, avec
l'`auth-service` de ce starter ou de l'autre : les deux starters ont les mêmes services, les
mêmes variables et le même `compose.yaml`.

## État fourni

- `reservation-service` : domaine des salles et réservations, cas d'usage d'ajout et de suppression,
  ports applicatifs et adapter mémoire ; l'API HTTP expose actuellement `/sante`.
- `auth-service` : inscription (`POST /auth/inscription`), mots de passe hachés en Argon2id,
  erreurs au format Problem Details. Connexion, jetons et refresh tokens sont à construire.
- `docs/adr/gabarit.md` : modèle pour vos ADR (Architecture Decision Records).
- `IA.md` : déclaration d'usage des assistants d'IA (intelligence artificielle), à tenir à jour.

Après toute modification d'un fichier `db/schema.sql` : `docker compose down -v && docker compose up -d`.
# reservation-de-salles

## Couches du `reservation-service`

Le diagramme reprend les classes actuellement présentes dans `reservation-service/src/reservation`.
Une flèche `A --> B` signifie que `A` dépend de `B` ; la flèche en pointillés indique
l'implémentation d'un port.

```mermaid
flowchart TB
    subgraph INFRA["infrastructure/"]
        HTTP["http.app.construire_app<br/>adapter HTTP"]
        MEM["MemoryAdapter<br/>adapter mémoire"]
    end

    subgraph APP["application/"]
        ADD["AddReservation<br/>cas d'usage"]
        REMOVE["RemoveReservation<br/>cas d'usage"]
        REPO["ReservationRepository (ABC)<br/>save / remove_reservation / find_reservation_by_id"]
        IDS["GenerateurId (Protocol)<br/>nouveau() → str"]
        NOT_FOUND["ReservationNotFound"]
    end

    subgraph DOMAIN["domain/"]
        ROOM["Salle"]
        RESERVATION["Reservation"]
        SLOT["Creneau"]
        INVALID["RequeteInvalide"]
    end

    MAIN["main.py<br/>composition root"] --> HTTP
    MEM -. "implémente" .-> REPO
    MEM --> RESERVATION
    MEM --> NOT_FOUND
    ADD --> REPO
    ADD --> IDS
    ADD --> ROOM
    REMOVE --> REPO
    REMOVE --> NOT_FOUND
    REMOVE --> ROOM
    ROOM --> RESERVATION
    ROOM --> INVALID
    RESERVATION --> ROOM
    SLOT --> INVALID
```

Les dépendances vont vers l'intérieur : `infrastructure` peut dépendre d'`application` et du
`domain`, tandis qu'`application` dépend du `domain`. Le `domain` ne dépend d'aucune autre couche.

## Erreurs HTTP du contrat de réservation

Les statuts 400, 404, 409 et 422 distinguent le format de la requête, l'existence des ressources,
la validité métier et les conflits avec l'état courant. Une liste de salles vide ou un planning
sans réservation sont des réponses `200` avec `[]`, pas des erreurs 404.

| Erreur | Statut | Route |
|---|---:|---|
| JSON illisible, champ requis manquant, type invalide, UUID/date impossible à parser | 400 | `GET /salles/{salleId}/planning`, `POST /reservations`, `GET /reservations/{reservationId}`, `DELETE /reservations/{reservationId}` |
| Route inconnue | 404 | Toutes les routes |
| Salle absente | 404 | `GET /salles/{salleId}/planning`, `POST /reservations` |
| Réservation absente (y compris une réservation déjà supprimée par une première annulation) | 404 | `GET /reservations/{reservationId}`, `DELETE /reservations/{reservationId}` |
| Créneau parsable mais incohérent : fin antérieure ou égale au début | 422 | `POST /reservations` |
| Fuseau horaire absent ou invalide | 400 | `POST /reservations` |
| Créneau chevauchant une réservation confirmée existante | 409 | `POST /reservations` |
| Identifiant de réservation déjà utilisé | 409 | `POST /reservations` |
| Deux écritures concurrentes demandent des créneaux qui se chevauchent : la première obtient le verrou de salle, la seconde relit l'état après le verrou et est refusée | 409 | `POST /reservations` |
| Erreur inattendue d'application ou d'infrastructure | 500 | Toutes les routes |

**400 ou 422 ?** `400` signifie que la représentation reçue ne peut pas être correctement
interprétée (syntaxe, champs, formats). `422` signifie que la requête est bien formée et ses
valeurs parsables, mais que l'intervalle ne respecte pas une règle métier. Ainsi, une date écrite
`demain` ou un horodatage sans fuseau vaut 400, tandis que deux dates ISO valides dont la fin
précède le début valent 422.

**409 ou 422 ?** `422` dépend uniquement des valeurs soumises et serait invalide quel que soit
l'état du système. `409` dépend de l'état courant : le créneau est valide isolément, mais ne peut
pas être confirmé car il chevauche une réservation existante ou concurrente. Le verrou PostgreSQL
par salle sérialise ces écritures; la contrainte d'exclusion en base constitue une protection
supplémentaire.

`GET /sante` et `GET /salles` n'ont pas d'entrée utilisateur à valider parmi ces catégories.
Une panne de service ou de base relève des erreurs d'infrastructure (5xx), hors de ce tableau.

### Erreurs du domaine et format HTTP

Les erreurs du domaine héritent de `ErreurDomaine` et portent un code stable (`creneau-invalide`,
`creneau-indisponible`). Les erreurs des cas d'usage héritent de `ErreurApplication` : par
exemple, `reservation-introuvable`, `salle-introuvable` et `reservation-deja-existante`.
L'adapter HTTP enregistre un gestionnaire central une fois à la composition de l'application et
traduit ces types par une table de correspondance; les routes ne choisissent pas de statut d'erreur.

Toutes les erreurs HTTP sont renvoyées en `application/problem+json`, avec `type`, `title`,
`status`, `instance` et `detail`. Les erreurs 400 de validation ajoutent `details`, un tableau
d'entrées `{champ, message}`. Les erreurs inconnues deviennent un 500 au contenu générique; le
détail de l'exception est journalisé côté serveur, jamais renvoyé au client. Les routes inconnues
sont également normalisées en Problem Details 404.

### Schémas d'entrée

L'adapter HTTP utilise des modèles Pydantic distincts pour le corps de création, le chemin du
planning, le chemin d'une réservation et la query du planning. Les identifiants sont des UUID,
les deux bornes du créneau sont des horodatages avec fuseau, et `date` est une date ISO. Le corps
de création ne contient actuellement aucun entier ni champ texte libre : `capacite` et tout autre
champ supplémentaire sont refusés, pas ignorés. Ce choix évite qu'un client croie qu'une donnée
inconnue a été prise en compte; il permet aussi de rejeter `capacite: "8"` sans conversion
silencieuse. Un texte vide pour une borne de créneau et un identifiant non UUID échouent de la
même façon à la validation de forme.

La réponse de validation reste une seule erreur HTTP 400, avec `details` contenant une entrée
par champ (`champ`, `message`). La forme ne duplique pas la règle métier « fin strictement après
début » : celle-ci reste vérifiée par le domaine et produit 422.