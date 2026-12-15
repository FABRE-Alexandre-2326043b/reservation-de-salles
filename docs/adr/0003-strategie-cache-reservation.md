# ADR 0003 - Cache et revalidation des réservations

- Statut : accepté
- Date : 2026-12-15

## Contexte

La lecture d'une réservation est une route fréquemment appelée et authentifiée. Elle est
alimentée par PostgreSQL et peut être servie depuis Redis par un cache-aside de 30 secondes.
Les écritures invalident l'entrée après leur succès. La réponse HTTP fournit aussi un ETag
calculé sur sa représentation JSON, `Cache-Control: no-cache` et une réponse 304 sans corps
lorsque le client présente l'ETag courant. La limite API est normalement de 100 requêtes par
minute et par IP.

Des mesures locales ont été prises le 15 décembre 2026 sur la même réservation et le même
poste, avec un JWT Bearer, Docker Compose, 20 connexions, pipelining 1, une durée de 10 secondes,
une charge offerte de 500 requêtes/s et un échantillonnage des latences à 100 ms. L'API Node.js
d'Autocannon 9.0.0 sous Node.js 24.7.0 a produit les charges. La limite a été relevée à
1 000 000/minute/IP pour comparer les lectures ; le cache a été préchauffé avant les essais
cache-aside et ETag.

| Option mesurée | Débit moyen | p50 | p99 | Codes |
|---|---:|---:|---:|---|
| Lecture sans cache | 64,0 req/s (648 / 10,12 s) | 155 ms | 1 518 ms | 200 : 648 |
| Cache-aside Redis, TTL 30 s | 72,5 req/s (742 / 10,24 s) | 135 ms | 563 ms | 200 : 742 |
| Cache-aside et revalidation ETag | 81,8 req/s (829 / 10,13 s) | 121 ms | 469 ms | 304 : 829 |

Lors d'un essai distinct avec la limite normale de 100/minute/IP et la même charge offerte,
2 231 réponses ont été obtenues en 10,14 s : 100 réponses 200 et 2 131 réponses 429, soit
95,5 % de rejets. Ce résultat vérifie le comportement du limiteur ; il ne représente pas un
débit utile de lecture.

## Options envisagées

1. **Lire systématiquement PostgreSQL, sans cache**
   - Avantages : une seule source de vérité et aucune invalidation à maintenir.
   - Inconvénients : chaque lecture sollicite la base ; sur cet essai, le p99 atteint 1 518 ms
     et le débit mesuré est de 64,0 req/s.
2. **Cache-aside Redis avec TTL et invalidation après écriture**
   - Avantages : réduit les lectures répétées en base ; le TTL de sécurité borne la durée d'une
     entrée qui aurait échappé à l'invalidation. Le débit mesuré progresse de 13,3 % et le p99
     baisse de 62,9 % par rapport à la lecture sans cache.
   - Inconvénients : ajoute Redis au chemin de lecture et impose d'invalider après chaque
     écriture réussie ; Redis peut servir une valeur périmée jusqu'au TTL si l'invalidation
     échoue.
3. **Cache-aside Redis et revalidation HTTP par ETag**
   - Avantages : combine les lectures répétées depuis Redis et l'absence de corps transféré
     lorsque le client a déjà la représentation courante. Sur cet essai, le débit progresse
     de 27,8 % et le p99 baisse de 69,1 % par rapport à la lecture sans cache.
   - Inconvénients : la requête traverse toujours l'authentification et le service, qui doit
     recalculer la représentation et l'ETag ; cette optimisation ne supprime pas le coût de
     validation côté serveur.

## Décision

Combiner le cache-aside Redis avec la revalidation ETag. Les essais montrent le meilleur
résultat combiné parmi les options comparées : 81,8 req/s, un p99 de 469 ms et uniquement des
réponses 304 lorsque l'ETag est courant. Le cache reste borné à 30 secondes et les écritures
invalident l'entrée après leur succès ; l'ETag permet ensuite au client de ne pas retransférer
une représentation inchangée.

Conserver la limite de 100 requêtes/minute/IP pour l'API métier. Les 95,5 % de réponses 429
observées lors de la charge volontairement supérieure au seuil montrent que la limite est
effective, et non une amélioration de capacité à rechercher.

## Conséquences

- Redis devient une dépendance du chemin de lecture cache-aside ; une erreur Redis doit être
  traitée explicitement selon le comportement prévu par l'adapter, sans servir silencieusement
  de valeur périmée.
- Toute écriture réussie de la réservation doit invalider son entrée de cache ; les tests
  d'invalidation et de relecture restent nécessaires.
- Le client doit conserver l'ETag reçu et le renvoyer dans `If-None-Match`. Une réponse 304
  n'a pas de corps ; le client réutilise alors sa représentation locale.
- Les mesures sont indicatives du poste et de la configuration de développement. Elles ne
  constituent pas un objectif de production et doivent être répétées avec un jeu de données et
  une infrastructure représentatifs avant toute décision de capacité.
