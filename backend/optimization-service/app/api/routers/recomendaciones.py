from fastapi import APIRouter, Depends

from app.domain.alcance import Alcance
from app.api.deps import (
    get_recomendaciones_service,
    get_decisiones_service,
    get_simulacion_service,
)

router = APIRouter(prefix="/recomendaciones", tags=["Recomendaciones"])


@router.get("/{no_contrato}/{cod_retail}")
async def listar(
    no_contrato: str,
    cod_retail: str,
    service=Depends(get_recomendaciones_service),
):
    return await service.listar(no_contrato, cod_retail)


# Debe declararse antes que /{id_recomendacion}/aceptar: si no, "lote" se toma
# como id_recomendacion y la petición responde 422.
@router.post("/{no_contrato}/{cod_retail}/lote/aceptar")
async def aceptar_lote(no_contrato: str, cod_retail: str, ids: list[int], service=Depends(get_decisiones_service)):
    return await service.aceptar_lote(Alcance.contrato(no_contrato, cod_retail), ids)


@router.post("/{no_contrato}/{cod_retail}/{id_recomendacion}/aceptar")
async def aceptar(no_contrato: str, cod_retail: str, id_recomendacion: int, service=Depends(get_decisiones_service)):
    return await service.aceptar(Alcance.contrato(no_contrato, cod_retail), id_recomendacion)


@router.post("/{no_contrato}/{cod_retail}/{id_recomendacion}/rechazar")
async def rechazar(no_contrato: str, cod_retail: str, id_recomendacion: int, motivo: str | None = None, service=Depends(get_decisiones_service)):
    return await service.rechazar(Alcance.contrato(no_contrato, cod_retail), id_recomendacion, motivo)


@router.post("/{no_contrato}/{cod_retail}/{id_recomendacion}/ajustar")
async def ajustar(
    no_contrato: str,
    cod_retail: str,
    id_recomendacion: int,
    hora: str,
    simulacion=Depends(get_simulacion_service),
    service=Depends(get_decisiones_service),
):
    alcance = Alcance.contrato(no_contrato, cod_retail)
    sim = await simulacion.simular(alcance, id_recomendacion, hora)
    return await service.ajustar(alcance, id_recomendacion, hora, sim)


@router.get("/{no_contrato}/{cod_retail}/{id_recomendacion}/simulacion")
async def simular(no_contrato: str, cod_retail: str, id_recomendacion: int, hora: str, service=Depends(get_simulacion_service)):
    return await service.simular(Alcance.contrato(no_contrato, cod_retail), id_recomendacion, hora)
