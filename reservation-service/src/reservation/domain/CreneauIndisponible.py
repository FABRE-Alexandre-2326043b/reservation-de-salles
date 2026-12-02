from .ErreurDomaine import ErreurDomaine


class CreneauIndisponible(ErreurDomaine):
    """Raised when a reservation overlaps an existing reservation."""

    code = "creneau-indisponible"
