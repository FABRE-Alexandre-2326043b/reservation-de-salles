from .ErreurApplication import ErreurApplication


class SalleNotFound(ErreurApplication):
    code = "salle-introuvable"

    def __init__(self, salle_id: str):
        self.salle_id = salle_id
        super().__init__(f"Salle with ID {salle_id} not found.")
