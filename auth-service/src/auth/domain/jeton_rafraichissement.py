from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class JetonRafraichissement:
    id: str
    famille_id: str
    utilisateur_id: str
    empreinte: str
    expire_le: datetime
    utilise_le: datetime | None = None
    revoque_le: datetime | None = None
