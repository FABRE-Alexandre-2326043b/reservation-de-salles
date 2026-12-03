class IdentifiantsInvalides(Exception):
    code = "identifiants-invalides"

    def __init__(self) -> None:
        super().__init__("E-mail ou mot de passe invalide.")


class JetonRafraichissementInvalide(Exception):
    code = "refresh-token-invalide"

    def __init__(self) -> None:
        super().__init__("Refresh token invalide.")
