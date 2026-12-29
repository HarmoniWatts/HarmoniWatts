# api/routers/viviendas.py
"""
Rutas del usuario (frontend e insights-service): se identifican por vivienda y llevan el JWT del
usuario. vivienda_del_usuario comprueba con vivienda-api que la vivienda sea suya (401 / 404).
Las rutas por contrato (oportunidades, recomendaciones, decisiones…) son solo entre servicios.
"""
from datetime import date

from fastapi import APIRouter, Body, Depends, Path, Query
from pydantic import BaseModel, Field

from app.api.deps import (
    get_ahorro_service,
    get_decisiones_service,
    get_periodos_usuario_service,
    get_preferencia_service,
    get_ranking_service,
    get_recomendaciones_service,
    get_simulacion_service,
    token_usuario,
    vivienda_del_usuario,
)
from app.domain.alcance import Alcance

router = APIRouter(prefix="/viviendas", tags=["Rutas del usuario"])

HORA = Query(pattern=r"^([01]\d|2[0-3]):[0-5]\d$", description="HH:MM")


@router.get("/{id_vivienda}/oportunidades")
async def oportunidades(
    id_vivienda: int = Path(ge=1),
    authorization: str = Depends(token_usuario),
    service=Depends(get_ranking_service),
):
    """Ranking de ventanas de oportunidad de una vivienda del usuario (HAR-29)."""
    return await service.ranking_usuario(id_vivienda, authorization)


class BalanceIn(BaseModel):
    balance: int = Field(ge=1, le=100, description="1 = máximo confort … 100 = máximo ahorro")


@router.get("/{id_vivienda}/preferencia")
async def preferencia(
    id_vivienda: int = Depends(vivienda_del_usuario),
    service=Depends(get_preferencia_service),
):
    """Balance ahorro/confort de la vivienda y su efecto en las recomendaciones (HAR-40). Por defecto, 50."""
    return service.obtener(id_vivienda)


@router.put("/{id_vivienda}/preferencia")
async def guardar_preferencia(
    body: BalanceIn,
    id_vivienda: int = Depends(vivienda_del_usuario),
    authorization: str = Depends(token_usuario),
    service=Depends(get_preferencia_service),
):
    """HAR-40. Guarda el balance y recalcula las ventanas y las recomendaciones pendientes de hoy."""
    return await service.guardar(id_vivienda, body.balance, authorization)


@router.get("/{id_vivienda}/periodos-criticos")
async def periodos_criticos(
    id_vivienda: int = Path(ge=1),
    authorization: str = Depends(token_usuario),
    service=Depends(get_periodos_usuario_service),
):
    """Franjas de hoy con el precio en el 20 % más caro del día: cuándo evitar consumir (HAR-30)."""
    return await service.listar_usuario(id_vivienda, authorization)


@router.get("/{id_vivienda}/recomendaciones")
async def recomendaciones(
    id_vivienda: int = Depends(vivienda_del_usuario),
    fecha: date | None = Query(None, description="YYYY-MM-DD; por defecto, hoy"),
    estado: str | None = Query(None, pattern="^(pendiente|aplicada|descartada)$"),
    service=Depends(get_recomendaciones_service),
):
    """Recomendaciones guardadas del día, con su id_recomendacion y la decisión si la hay (HAR-34)."""
    return await service.listar_vivienda(id_vivienda, fecha, estado)


# Antes que /{id_recomendacion}/…: si no, «lote» se toma como id_recomendacion
@router.post("/{id_vivienda}/recomendaciones/lote/aceptar")
async def aceptar_lote(
    id_vivienda: int = Depends(vivienda_del_usuario),
    ids: list[int] = Body(min_length=1, max_length=50),
    service=Depends(get_decisiones_service),
):
    """Acepta varias recomendaciones; el resultado viene por cada una (HAR-37)."""
    return await service.aceptar_lote(Alcance.vivienda(id_vivienda), ids)


@router.post("/{id_vivienda}/recomendaciones/{id_recomendacion}/aceptar")
async def aceptar(
    id_recomendacion: int = Path(ge=1),
    id_vivienda: int = Depends(vivienda_del_usuario),
    service=Depends(get_decisiones_service),
):
    """HAR-35."""
    return await service.aceptar(Alcance.vivienda(id_vivienda), id_recomendacion)


@router.post("/{id_vivienda}/recomendaciones/{id_recomendacion}/rechazar")
async def rechazar(
    id_recomendacion: int = Path(ge=1),
    motivo: str | None = Query(None, max_length=255),
    id_vivienda: int = Depends(vivienda_del_usuario),
    service=Depends(get_decisiones_service),
):
    """HAR-35. motivo es opcional."""
    return await service.rechazar(Alcance.vivienda(id_vivienda), id_recomendacion, motivo)


@router.post("/{id_vivienda}/recomendaciones/{id_recomendacion}/ajustar")
async def ajustar(
    id_recomendacion: int = Path(ge=1),
    hora: str = HORA,
    id_vivienda: int = Depends(vivienda_del_usuario),
    authorization: str = Depends(token_usuario),
    simulacion=Depends(get_simulacion_service),
    service=Depends(get_decisiones_service),
):
    """HAR-36. Acepta la recomendación a la hora elegida por el usuario.

    422 si esa hora cae en un bloque de confort o pisa otro uso del aparato. Guarda el ahorro
    simulado a esa hora, que es el que suma el ahorro acumulado.
    """
    alcance = Alcance.vivienda(id_vivienda)
    sim = await simulacion.simular(alcance, id_recomendacion, hora, authorization)
    return await service.ajustar(alcance, id_recomendacion, hora, sim)


@router.get("/{id_vivienda}/recomendaciones/{id_recomendacion}/simulacion")
async def simulacion(
    id_recomendacion: int = Path(ge=1),
    hora: str = HORA,
    id_vivienda: int = Depends(vivienda_del_usuario),
    authorization: str = Depends(token_usuario),
    service=Depends(get_simulacion_service),
):
    """HAR-36. Costo y ahorro del uso a la hora elegida, con la tarifa y el confort de la vivienda."""
    return await service.simular(Alcance.vivienda(id_vivienda), id_recomendacion, hora, authorization)


@router.get("/{id_vivienda}/ahorro")
async def ahorro(
    id_vivienda: int = Depends(vivienda_del_usuario),
    desde: date | None = Query(None, description="YYYY-MM-DD; por defecto, desde la primera decisión"),
    hasta: date | None = Query(None, description="YYYY-MM-DD; por defecto, hoy"),
    service=Depends(get_ahorro_service),
):
    """Ahorro acumulado por las recomendaciones aceptadas o ajustadas (HAR-18)."""
    return await service.acumulado(Alcance.vivienda(id_vivienda), desde, hasta)


@router.get("/{id_vivienda}/decisiones")
async def decisiones(
    id_vivienda: int = Depends(vivienda_del_usuario),
    service=Depends(get_decisiones_service),
):
    """Historial de decisiones de la vivienda, de la más reciente a la más antigua (HAR-41)."""
    return await service.listar(Alcance.vivienda(id_vivienda))
