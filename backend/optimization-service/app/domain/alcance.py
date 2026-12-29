"""A quién pertenece una recomendación: un contrato (rutas entre servicios) o una vivienda del usuario."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Alcance:
    no_contrato: str | None = None
    cod_retail: str | None = None
    id_vivienda: int | None = None

    @classmethod
    def contrato(cls, no_contrato: str, cod_retail: str) -> "Alcance":
        return cls(no_contrato=no_contrato, cod_retail=cod_retail)

    @classmethod
    def vivienda(cls, id_vivienda: int) -> "Alcance":
        return cls(id_vivienda=id_vivienda)

    def incluye(self, recomendacion) -> bool:
        if self.id_vivienda is not None:
            return recomendacion.id_vivienda == self.id_vivienda
        return (
            recomendacion.no_contrato == self.no_contrato
            and recomendacion.cod_comercializadora == self.cod_retail
        )
