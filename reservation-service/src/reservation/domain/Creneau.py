from .CreneauInvalide import CreneauInvalide

class Creneau:
    def __init__(self, start_time, end_time):
        if start_time >= end_time:
            raise CreneauInvalide("Start time must be before end time")
        self.start_time = start_time
        self.end_time = end_time

    def overlaps(self, other):
        return self.start_time < other.end_time and self.end_time > other.start_time