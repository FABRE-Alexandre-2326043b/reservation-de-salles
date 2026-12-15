from redis.asyncio import Redis

from .limiteur import DecisionLimite, LimiteurHttp

_SCRIPT_FENETRE_FIXE = """
local compteur = tonumber(redis.call('GET', KEYS[1]) or '0')
local limite = tonumber(ARGV[1])
local fenetre_ms = tonumber(ARGV[2]) * 1000

if compteur >= limite then
    local restant_ms = redis.call('PTTL', KEYS[1])
    if restant_ms < 0 then
        redis.call('PEXPIRE', KEYS[1], fenetre_ms)
        restant_ms = fenetre_ms
    end
    return {0, 0, math.max(1, math.ceil(restant_ms / 1000))}
end

compteur = redis.call('INCR', KEYS[1])
if compteur == 1 then
    redis.call('PEXPIRE', KEYS[1], fenetre_ms)
end

local restant_ms = redis.call('PTTL', KEYS[1])
return {1, limite - compteur, math.max(1, math.ceil(restant_ms / 1000))}
"""


class LimiteurRedis(LimiteurHttp):
    def __init__(self, client: Redis) -> None:
        self._client = client

    async def verifier_et_consumer(
        self, cle: str, limite: int, fenetre_secondes: int
    ) -> DecisionLimite:
        if limite < 1 or fenetre_secondes < 1:
            raise ValueError("La limite et la fenêtre doivent être positives.")

        autorisee, restantes, delai_reessai = await self._client.eval(
            _SCRIPT_FENETRE_FIXE,
            1,
            cle,
            limite,
            fenetre_secondes,
        )
        return DecisionLimite(
            bool(autorisee),
            limite,
            int(restantes),
            int(delai_reessai),
        )
