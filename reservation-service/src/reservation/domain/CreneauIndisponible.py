from .RequeteInvalide import RequeteInvalide


class CreneauIndisponible(RequeteInvalide):
    """Raised when a reservation overlaps an existing reservation."""
