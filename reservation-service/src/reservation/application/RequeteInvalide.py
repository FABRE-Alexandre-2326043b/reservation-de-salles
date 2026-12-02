from .ErreurApplication import ErreurApplication


class RequeteInvalide(ErreurApplication):
    code = "requete-invalide"

    def __init__(self, message: str, details: list[dict[str, str]] | None = None):
        self.details = details or []
        super().__init__(message)
