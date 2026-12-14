from datetime import UTC, datetime


class HorlogeSysteme:
    def maintenant(self) -> datetime:
        return datetime(2026, 12, 14, 12, tzinfo=UTC)
