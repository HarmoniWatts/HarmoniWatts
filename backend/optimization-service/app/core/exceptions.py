class NotFoundError(Exception):
    """El recurso pedido no existe o no pertenece al contrato."""


class InvalidInputError(Exception):
    """Un dato de entrada no tiene el formato esperado."""


class UnauthorizedError(Exception):
    """Falta el token o no es válido."""
