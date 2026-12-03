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

-- Mise à niveau de la table créée par l'ancienne version qui ne stockait que
-- l'empreinte, l'utilisateur et la date de création.
ALTER TABLE refresh_tokens ADD COLUMN IF NOT EXISTS id UUID;
ALTER TABLE refresh_tokens ADD COLUMN IF NOT EXISTS famille_id UUID;
ALTER TABLE refresh_tokens ADD COLUMN IF NOT EXISTS expire_le TIMESTAMPTZ;
ALTER TABLE refresh_tokens ADD COLUMN IF NOT EXISTS utilise_le TIMESTAMPTZ;
ALTER TABLE refresh_tokens ADD COLUMN IF NOT EXISTS revoque_le TIMESTAMPTZ;

UPDATE refresh_tokens
SET id = COALESCE(id, gen_random_uuid()),
    famille_id = COALESCE(famille_id, gen_random_uuid()),
    expire_le = COALESCE(expire_le, CURRENT_TIMESTAMP + INTERVAL '30 days')
WHERE id IS NULL OR famille_id IS NULL OR expire_le IS NULL;

ALTER TABLE refresh_tokens ALTER COLUMN id SET NOT NULL;
ALTER TABLE refresh_tokens ALTER COLUMN famille_id SET NOT NULL;
ALTER TABLE refresh_tokens ALTER COLUMN expire_le SET NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS refresh_tokens_id_unique ON refresh_tokens (id);
CREATE INDEX IF NOT EXISTS refresh_tokens_famille_idx ON refresh_tokens (famille_id);
