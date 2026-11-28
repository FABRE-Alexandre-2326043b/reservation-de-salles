from abc import ABC, abstractmethod

class ReservationRepository(ABC):
    def __init__(self):
        self.reservations = []

    @abstractmethod
    def save(self, reservation):
        """Add a reservation to the repository."""
        pass

    @abstractmethod
    def remove_reservation(self, reservation):
        """Remove a reservation from the repository."""
        pass

    @abstractmethod
    def find_reservation_by_id(self, reservation_id):
        """Find a reservation by its ID."""
        pass
