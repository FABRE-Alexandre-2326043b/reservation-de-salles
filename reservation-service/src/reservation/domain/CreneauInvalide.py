from .ErreurDomaine import ErreurDomaine


class CreneauInvalide(ErreurDomaine):
    """Raised when a well-formed time interval violates a domain invariant."""

    code = "creneau-invalide"
