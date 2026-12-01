from .SalleRepository import SalleRepository


class ListerSalles:
    def __init__(self, salle_repository: SalleRepository):
        self.salle_repository = salle_repository

    async def execute(self):
        return await self.salle_repository.find_all()
