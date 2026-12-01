from dataclasses import dataclass
from datetime import date
from collections.abc import AsyncGenerator, Callable

from fastapi import Depends, FastAPI, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from reservation.application.AddReservation import AddReservation
from reservation.application.ConsulterPlanningSalle import ConsulterPlanningSalle
from reservation.application.ConsulterReservation import ConsulterReservation
from reservation.application.ListerSalles import ListerSalles
from reservation.application.ReservationNotFound import ReservationNotFound
from reservation.application.RemoveReservation import RemoveReservation
from reservation.application.SalleNotFound import SalleNotFound
from reservation.domain.CreneauIndisponible import CreneauIndisponible
from reservation.domain.RequeteInvalide import RequeteInvalide
from reservation.domain.Reservation import Reservation
from reservation.domain.Salle import Salle


@dataclass(frozen=True)
class CasUsageHttp:
    lister_salles: ListerSalles
    consulter_planning: ConsulterPlanningSalle
    add_reservation: AddReservation
    consulter_reservation: ConsulterReservation
    remove_reservation: RemoveReservation


class CreneauRequete(BaseModel):
    debut: str
    fin: str


class ReservationRequete(BaseModel):
    salleId: str
    membreId: str
    creneau: CreneauRequete


def representer_salle(salle: Salle) -> dict[str, object]:
    return {
        "id": salle.salle_id,
        "nom": salle.nom,
        "capacite": salle.capacite,
    }


def representer_reservation(reservation: Reservation) -> dict[str, object]:
    return {
        "id": reservation.reservation_id,
        "salleId": reservation.room.salle_id,
        "membreId": reservation.user_id,
        "creneau": {
            "debut": reservation.start_date,
            "fin": reservation.end_date,
        },
        "statut": "CONFIRMEE",
        "creeLe": reservation.created_at,
    }


def ajouter_routes(
    app: FastAPI,
    cas_usage: CasUsageHttp | None = None,
    cas_usage_factory: Callable[[object], CasUsageHttp] | None = None,
) -> None:
    async def obtenir_cas_usage(
        request: Request,
    ) -> AsyncGenerator[CasUsageHttp, None]:
        if cas_usage is not None:
            yield cas_usage
            return
        if cas_usage_factory is None:
            raise RuntimeError("Aucun cas d'usage HTTP n'est configuré.")

        async with request.app.state.database_pool.acquire() as connection:
            yield cas_usage_factory(connection)

    @app.exception_handler(RequestValidationError)
    async def requete_invalide(
        request: Request, erreur: RequestValidationError
    ) -> JSONResponse:
        message = "Les données de la requête sont invalides."
        if not erreur.errors():
            message = f"La requête {request.url.path} est invalide."
        return JSONResponse(
            status_code=400,
            content={
                "code": "REQUETE_INVALIDE",
                "message": message,
            },
        )

    @app.exception_handler(RequeteInvalide)
    async def creneau_invalide(_: Request, erreur: RequeteInvalide) -> JSONResponse:
        return JSONResponse(
            status_code=400,
            content={"code": "CRENEAU_INVALIDE", "message": str(erreur)},
        )

    @app.exception_handler(CreneauIndisponible)
    async def creneau_indisponible(
        _: Request, erreur: CreneauIndisponible
    ) -> JSONResponse:
        return JSONResponse(
            status_code=409,
            content={"code": "CRENEAU_INDISPONIBLE", "message": str(erreur)},
        )

    @app.exception_handler(ReservationNotFound)
    async def reservation_introuvable(
        _: Request, erreur: ReservationNotFound
    ) -> JSONResponse:
        return JSONResponse(
            status_code=404,
            content={"code": "RESERVATION_INTROUVABLE", "message": str(erreur)},
        )

    @app.exception_handler(SalleNotFound)
    async def salle_introuvable(_: Request, erreur: SalleNotFound) -> JSONResponse:
        return JSONResponse(
            status_code=404,
            content={"code": "SALLE_INTROUVABLE", "message": str(erreur)},
        )

    @app.get("/salles", status_code=200)
    async def lister_salles(
        cas: CasUsageHttp = Depends(obtenir_cas_usage),
    ) -> list[dict[str, object]]:
        salles = await cas.lister_salles.execute()
        return [representer_salle(salle) for salle in salles]

    @app.get("/salles/{salle_id}/planning", status_code=200)
    async def consulter_planning(
        salle_id: str,
        date_planning: date = Query(alias="date"),
        cas: CasUsageHttp = Depends(obtenir_cas_usage),
    ) -> list[dict[str, object]]:
        reservations = await cas.consulter_planning.execute(
            salle_id, date_planning.isoformat()
        )
        return [representer_reservation(reservation) for reservation in reservations]

    @app.post("/reservations", status_code=201)
    async def creer_reservation(
        requete: ReservationRequete,
        response: Response,
        cas: CasUsageHttp = Depends(obtenir_cas_usage),
    ) -> dict[str, object]:
        reservation = await cas.add_reservation.execute(
            requete.salleId,
            requete.membreId,
            requete.creneau.debut,
            requete.creneau.fin,
        )
        response.headers["Location"] = f"/reservations/{reservation.reservation_id}"
        return representer_reservation(reservation)

    @app.get("/reservations/{reservation_id}", status_code=200)
    async def consulter_reservation(
        reservation_id: str,
        cas: CasUsageHttp = Depends(obtenir_cas_usage),
    ) -> dict[str, object]:
        reservation = await cas.consulter_reservation.execute(reservation_id)
        return representer_reservation(reservation)

    @app.delete("/reservations/{reservation_id}", status_code=204)
    async def annuler_reservation(
        reservation_id: str,
        cas: CasUsageHttp = Depends(obtenir_cas_usage),
    ) -> Response:
        await cas.remove_reservation.execute(reservation_id)
        return Response(status_code=204)
