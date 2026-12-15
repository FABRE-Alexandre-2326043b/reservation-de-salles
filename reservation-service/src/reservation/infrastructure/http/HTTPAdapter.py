from dataclasses import dataclass
from datetime import date
from collections.abc import AsyncGenerator, Callable
from hashlib import sha256
import re
from typing import Annotated
from uuid import UUID

from fastapi import Depends, FastAPI, Query, Request, Response
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import AwareDatetime, BaseModel, ConfigDict

from reservation.application.AddReservation import AddReservation
from reservation.application.ConsulterPlanningSalle import ConsulterPlanningSalle
from reservation.application.ConsulterReservation import ConsulterReservation
from reservation.application.Demandeur import Demandeur
from reservation.application.ErreursSecurite import AuthentificationInvalide
from reservation.application.ListerSalles import ListerSalles
from reservation.application.RemoveReservation import RemoveReservation
from reservation.application.ports import Horloge
from reservation.application.ReservationConfirmee import (
    PublicateurEvenementsReservations,
)
from reservation.infrastructure.CachedReservationRepository import CacheReservations
from reservation.domain.Reservation import Reservation
from reservation.domain.Salle import Salle
from reservation.infrastructure.security.VerificateurJwt import VerificateurJwt


@dataclass(frozen=True)
class CasUsageHttp:
    lister_salles: ListerSalles
    consulter_planning: ConsulterPlanningSalle
    add_reservation: AddReservation
    consulter_reservation: ConsulterReservation
    remove_reservation: RemoveReservation
    horloge: Horloge


class SchemaRequete(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class CreneauRequete(SchemaRequete):
    debut: AwareDatetime
    fin: AwareDatetime


class ReservationRequete(SchemaRequete):
    salleId: UUID
    membreId: UUID
    creneau: CreneauRequete


class PlanningPath(SchemaRequete):
    salle_id: UUID


class PlanningQuery(SchemaRequete):
    date: date


class ReservationPath(SchemaRequete):
    reservation_id: UUID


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


def if_none_match_correspond(valeur: str | None, etag: str) -> bool:
    if valeur is None:
        return False
    candidats = re.findall(r'(?:W/)?"[^"]*"|\*', valeur)
    return "*" in candidats or any(
        candidat.removeprefix("W/") == etag for candidat in candidats
    )


def ajouter_routes(
    app: FastAPI,
    cas_usage: CasUsageHttp | None = None,
    cas_usage_factory: (
        Callable[
            [object, PublicateurEvenementsReservations, CacheReservations | None],
            CasUsageHttp,
        ]
        | None
    ) = None,
    verificateur_jwt: VerificateurJwt | None = None,
) -> None:
    if verificateur_jwt is None:
        raise RuntimeError("Aucun vérificateur de jeton n'est configuré.")

    bearer = HTTPBearer(auto_error=False)

    async def obtenir_demandeur(
        identifiants: Annotated[
            HTTPAuthorizationCredentials | None, Depends(bearer)
        ],
    ) -> Demandeur:
        if identifiants is None or identifiants.scheme.lower() != "bearer":
            raise AuthentificationInvalide()
        return await verificateur_jwt.verifier(identifiants.credentials)

    async def obtenir_cas_usage(
        request: Request,
    ) -> AsyncGenerator[CasUsageHttp, None]:
        if cas_usage is not None:
            yield cas_usage
            return
        if cas_usage_factory is None:
            raise RuntimeError("Aucun cas d'usage HTTP n'est configuré.")

        async with request.app.state.database_pool.acquire() as connection:
            yield cas_usage_factory(
                connection,
                request.app.state.event_publisher,
                getattr(request.app.state, "cache_reservations", None),
            )

    @app.get("/salles", dependencies=[Depends(obtenir_demandeur)])
    async def lister_salles(
        cas: CasUsageHttp = Depends(obtenir_cas_usage),
    ) -> list[dict[str, object]]:
        salles = await cas.lister_salles.execute()
        return [representer_salle(salle) for salle in salles]

    @app.get(
        "/salles/{salle_id}/planning",
        dependencies=[Depends(obtenir_demandeur)],
    )
    async def consulter_planning(
        chemin: Annotated[PlanningPath, Depends()],
        query: Annotated[PlanningQuery, Query()],
        cas: CasUsageHttp = Depends(obtenir_cas_usage),
    ) -> list[dict[str, object]]:
        reservations = await cas.consulter_planning.execute(
            str(chemin.salle_id), query.date.isoformat()
        )
        return [representer_reservation(reservation) for reservation in reservations]

    @app.post("/reservations", status_code=201)
    async def creer_reservation(
        requete: ReservationRequete,
        response: Response,
        demandeur: Demandeur = Depends(obtenir_demandeur),
        cas: CasUsageHttp = Depends(obtenir_cas_usage),
    ) -> dict[str, object]:
        reservation = await cas.add_reservation.execute(
            str(requete.salleId),
            str(requete.membreId),
            requete.creneau.debut.isoformat(),
            requete.creneau.fin.isoformat(),
            demandeur,
            cas.horloge.maintenant(),
        )
        response.headers["Location"] = f"/reservations/{reservation.reservation_id}"
        return representer_reservation(reservation)

    @app.get("/reservations/{reservation_id}")
    async def consulter_reservation(
        chemin: Annotated[ReservationPath, Depends()],
        request: Request,
        demandeur: Demandeur = Depends(obtenir_demandeur),
        cas: CasUsageHttp = Depends(obtenir_cas_usage),
    ) -> Response:
        reservation = await cas.consulter_reservation.execute(
            str(chemin.reservation_id), demandeur
        )
        representation = JSONResponse(
            content=representer_reservation(reservation)
        )
        etag = f'"{sha256(representation.body).hexdigest()}"'
        entetes = {
            "ETag": etag,
            "Cache-Control": "no-cache",
        }
        if if_none_match_correspond(
            request.headers.get("if-none-match"), etag
        ):
            return Response(status_code=304, headers=entetes)
        representation.headers.update(entetes)
        return representation

    @app.delete("/reservations/{reservation_id}", status_code=204)
    async def annuler_reservation(
        chemin: Annotated[ReservationPath, Depends()],
        demandeur: Demandeur = Depends(obtenir_demandeur),
        cas: CasUsageHttp = Depends(obtenir_cas_usage),
    ) -> Response:
        await cas.remove_reservation.execute(
            str(chemin.reservation_id),
            demandeur,
            cas.horloge.maintenant(),
        )
        return Response(status_code=204)
