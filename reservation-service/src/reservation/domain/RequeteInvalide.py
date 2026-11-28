class RequeteInvalide(Exception):
    """Exception raised for invalid requests in the reservation domain."""
    def __init__(self, message: str):
        super().__init__(message)