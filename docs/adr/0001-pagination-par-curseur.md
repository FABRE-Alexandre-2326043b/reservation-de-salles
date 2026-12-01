# ADR 0001 - Pagination par curseur

- Statut : proposé
- Date : 2026-11-29

## Contexte

La future API de réservation devra permettre de parcourir des listes potentiellement volumineuses.
La pagination doit limiter la quantité de données renvoyée par requête et rester prévisible quand
des réservations sont ajoutées ou supprimées pendant le parcours. L’API est décrite par un contrat
OpenAPI et le stockage pourra évoluer ; la solution ne doit donc pas dépendre d’un numéro de page
ou d’un type de base de données particulier. Elle nécessite toutefois un ordre de tri stable et
déterministe.

## Options envisagées

1. **Pagination par décalage (`limit` et `offset`)**
   - Avantages : simple à comprendre et à implémenter ; permet de sauter directement à une page.
   - Inconvénients : les insertions et suppressions peuvent déplacer les résultats entre les pages
     et faire apparaître des doublons ou des omissions ; les grands décalages peuvent coûter cher
     au stockage.
2. **Pagination par curseur (`limit` et `cursor`)**
   - Avantages : permet de continuer après le dernier élément reçu ; reste plus stable face aux
     changements de la liste et évite les grands décalages.
   - Inconvénients : ne permet pas de sauter directement à une page arbitraire ; exige un tri
     déterministe, un curseur opaque validé par le serveur et une gestion explicite des curseurs
     invalides ou expirés.

## Décision

Pour les routes de liste de réservations, retenir la pagination par curseur, avec une taille de
page bornée et un ordre total stable fondé sur une clé unique. Le curseur sera opaque pour le
client et réutilisable uniquement avec les mêmes filtres et le même ordre de tri.

## Conséquences

- Les réponses peuvent être parcourues progressivement sans demander au serveur de compter ou de
  sauter un grand nombre d’éléments ; les changements en amont affectent moins les pages suivantes.
- L’API et ses consommateurs devront suivre le curseur renvoyé pour obtenir la page suivante ;
  l’accès direct à une page donnée et le retour à une page précédente ne sont pas garantis.
- Chaque requête de liste devra appliquer le même ordre stable et le stockage devra pouvoir
  rechercher les éléments après la position encodée par le curseur.
- Il faudra surveiller la taille maximale des pages, la validation des curseurs, leur durée de
  validité et le comportement lorsqu’un curseur est utilisé avec des filtres différents.