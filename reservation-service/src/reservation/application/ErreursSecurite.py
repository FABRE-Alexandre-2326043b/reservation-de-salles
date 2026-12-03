from .ErreurApplication import ErreurApplication


class AuthentificationInvalide(ErreurApplication):
    code = "authentification-invalide"

    def __init__(self) -> None:
        super().__init__("Jeton bearer absent ou invalide.")


class AccesInterdit(ErreurApplication):
    code = "acces-interdit"

    def __init__(self) -> None:
        super().__init__("Vous n'êtes pas autorisé à accéder à cette ressource.")
