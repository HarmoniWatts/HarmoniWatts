from fastapi import APIRouter, Depends, Query

from app.api.deps import (
    get_current_token,
    get_recomendaciones_service,
    get_decisiones_service,
)

router = APIRouter(prefix="/recomendaciones", tags=["Recomendaciones"])


@router.get("/{no_contrato}/{cod_retail}")
async def listar(
    no_contrato: str,
    cod_retail: str,
    token: str = Depends(get_current_token),
    service=Depends(get_recomendaciones_service),
):
    return await service.listar(no_contrato, cod_retail, token)

@router.post("/{no_contrato}/{cod_retail}/{id_recomendacion}/aceptar")
async def aceptar(no_contrato: str, cod_retail: str, id_recomendacion: int, token=Depends(get_current_token), service=Depends(get_decisiones_service)):
    return await service.aceptar(no_contrato, cod_retail, id_recomendacion, token)

@router.post("/{no_contrato}/{cod_retail}/{id_recomendacion}/rechazar")
async def rechazar(no_contrato: str, cod_retail: str, id_recomendacion: int, motivo: str = None, token=Depends(get_current_token), service=Depends(get_decisiones_service)):
    return await service.rechazar(no_contrato, cod_retail, id_recomendacion, motivo, token)

@router.post("/{no_contrato}/{cod_retail}/{id_recomendacion}/ajustar")
async def ajustar(no_contrato: str, cod_retail: str, id_recomendacion: int, hora: str, token=Depends(get_current_token), service=Depends(get_decisiones_service)):
    return await service.ajustar(no_contrato, cod_retail, id_recomendacion, hora, token)

@router.get("/{no_contrato}/{cod_retail}/{id_recomendacion}/simulacion")
async def simular(no_contrato: str, cod_retail: str, id_recomendacion: int, hora: str, token=Depends(get_current_token), service=Depends(get_recomendaciones_service)):
    return await service.simular(no_contrato, cod_retail, id_recomendacion, hora, token)

@router.post("/{no_contrato}/{cod_retail}/lote/aceptar")
async def aceptar_lote(no_contrato: str, cod_retail: str, ids: list[int], token=Depends(get_current_token), service=Depends(get_decisiones_service)):
    return await service.aceptar_lote(no_contrato, cod_retail, ids, token)