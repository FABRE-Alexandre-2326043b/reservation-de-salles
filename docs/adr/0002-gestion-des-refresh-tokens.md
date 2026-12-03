# ADR 0002 - Gestion des refresh tokens

- Statut : accepté
- Date : 2026-12-03

## Contexte

Le JWT d'accès est de courte durée (15 minutes), tandis qu'un client doit pouvoir renouveler
sa session sans redemander les identifiants. Le refresh token est opaque, révocable et à usage
unique. Son rejeu doit être détecté afin de révoquer tous les jetons de sa famille.

Le contrat actuel reçoit le refresh token dans le corps JSON de `POST /auth/rafraichir` et
`POST /auth/deconnexion`. Ces échanges doivent être faits sur TLS en dehors du développement
local. Le JWT d'accès, lui, est transmis aux routes métier dans `Authorization: Bearer`.
Le refresh token brut n'est jamais écrit dans la base : PostgreSQL conserve son empreinte
SHA-256, l'identifiant de famille, l'utilisateur, l'expiration et les dates d'utilisation et de
révocation.

## Options envisagées

1. **Stockage Web accessible au JavaScript (`localStorage` ou `sessionStorage`)**
   - Avantages : simple à mettre en place pour une application monopage et facile à transmettre
     dans le corps JSON existant.
   - Inconvénients : toute injection XSS peut lire et exfiltrer le refresh token ; le stockage
     persiste hors du contrôle direct du serveur. Cette option n'est pas retenue.
2. **Cookie `HttpOnly; Secure; SameSite`**
   - Avantages : le JavaScript de la page ne peut pas lire le cookie ; le navigateur gère son
     envoi et ses attributs de sécurité.
   - Inconvénients : l'envoi automatique expose aux attaques CSRF, qui nécessitent une défense
     complémentaire ; le contrat actuel attend un corps JSON et devrait être adapté pour lire le
     cookie. Une application Web devrait plutôt utiliser un BFF qui conserve le refresh token
     côté serveur et expose au navigateur un cookie de session `HttpOnly`.
3. **Stockage sécurisé fourni par la plateforme cliente**
   - Avantages : un client natif peut conserver le secret dans le trousseau système (Keychain,
     Keystore), sans le rendre accessible au stockage applicatif ordinaire ; le contrat JSON
     actuel reste applicable.
   - Inconvénients : l'intégration dépend de la plateforme et le secret reste accessible au
     processus client lorsqu'il doit être présenté.

## Décision

Les clients natifs conservent le refresh token dans le stockage sécurisé du système
(Keychain/Keystore), jamais dans les préférences ou fichiers ordinaires, et le transmettent
dans le corps JSON uniquement à l'auth-service via TLS. Un client Web ne doit pas conserver ce
jeton dans le stockage accessible au JavaScript : il passe par un BFF, qui le garde côté serveur
et fournit au navigateur une session portée par un cookie `HttpOnly; Secure; SameSite` avec une
protection CSRF adaptée.

Le refresh token a une durée de validité de 30 jours à compter de son émission. Chaque rotation
émet un successeur de la même famille avec une nouvelle échéance de 30 jours ; la durée est donc
glissante, et une famille peut continuer tant que ses jetons sont renouvelés avant expiration.
Chaque jeton ne peut être utilisé qu'une fois. La réutilisation d'un jeton consommé révoque la
famille entière, y compris le successeur. La valeur brute est renvoyée au client mais seule son
empreinte SHA-256 est stockée par auth-service. Si un BFF doit persister le jeton brut pour
l'utilisateur, il le chiffre au repos dans un stockage isolé.

## Conséquences

- Les clients doivent remplacer atomiquement le refresh token après chaque réponse réussie de
  `/auth/rafraichir` et effacer leur copie après une réponse `401`.
- Une reprise réseau ambiguë ne doit pas rejouer automatiquement l'ancien refresh token : le
  serveur interprète ce rejeu comme un possible vol et révoque la famille. Le client devra
  demander une nouvelle connexion.
- La révocation de famille empêche les renouvellements ; les JWT d'accès déjà émis restent
  acceptés jusqu'à leur expiration, au plus 15 minutes après émission.
- Le stockage de l'empreinte permet de vérifier et révoquer les jetons sans conserver de valeur
  réutilisable en cas de fuite de la base.
- Le scénario Bruno reproductible est dans
  [`auth-service/bruno/refresh-token-replay`](../../auth-service/bruno/refresh-token-replay/README.md).
