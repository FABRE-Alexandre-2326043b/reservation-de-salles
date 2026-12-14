-- Schéma de la base du service réservation, exécuté à la création du conteneur PostgreSQL.
-- Après modification : docker compose down -v && docker compose up -d
CREATE EXTENSION IF NOT EXISTS btree_gist;

CREATE TABLE IF NOT EXISTS salles (
  id       UUID PRIMARY KEY,
  nom      VARCHAR(100) NOT NULL,
  capacite INTEGER NOT NULL CHECK (capacite > 0)
);

INSERT INTO salles (id, nom, capacite)
VALUES ('3fa85f64-5717-4562-b3fc-2c963f66afa6', 'Salle Turing', 8)
ON CONFLICT (id) DO NOTHING;

CREATE TABLE IF NOT EXISTS reservations (
  id        UUID PRIMARY KEY,
  salle_id  UUID NOT NULL REFERENCES salles (id) ON DELETE RESTRICT,
  -- Les utilisateurs appartiennent à la base auth : une FK inter-base est impossible.
  membre_id UUID NOT NULL,
  debut     TIMESTAMPTZ NOT NULL,
  fin       TIMESTAMPTZ NOT NULL,
  statut    VARCHAR(10) NOT NULL DEFAULT 'CONFIRMEE'
            CHECK (statut IN ('CONFIRMEE', 'ANNULEE')),
  motif     VARCHAR(200),
  cree_le   TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT reservations_dates_valides CHECK (fin > debut),
  CONSTRAINT reservations_creneaux_sans_chevauchement
    EXCLUDE USING gist (
      salle_id WITH =,
      tstzrange(debut, fin, '[)') WITH &&
    )
    WHERE (statut = 'CONFIRMEE')
);

CREATE TABLE IF NOT EXISTS evenements_traites (
  id_evenement UUID PRIMARY KEY,
  traite_le    TIMESTAMPTZ NOT NULL
);
