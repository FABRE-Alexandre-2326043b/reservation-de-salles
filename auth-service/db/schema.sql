CREATE TABLE IF NOT EXISTS utilisateurs (
  id                UUID PRIMARY KEY,
  email             VARCHAR(254) NOT NULL UNIQUE,
  hash_mot_de_passe VARCHAR(200) NOT NULL,
  role              VARCHAR(20) NOT NULL
);

CREATE TABLE IF NOT EXISTS refresh_tokens (
  id             UUID PRIMARY KEY,
  famille_id     UUID NOT NULL,
  utilisateur_id UUID NOT NULL REFERENCES utilisateurs (id) ON DELETE CASCADE,
  empreinte      CHAR(64) NOT NULL UNIQUE,
  expire_le      TIMESTAMPTZ NOT NULL,
  utilise_le     TIMESTAMPTZ,
  revoque_le     TIMESTAMPTZ,
  cree_le        TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);