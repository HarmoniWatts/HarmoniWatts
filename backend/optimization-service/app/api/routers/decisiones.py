from datetime import date

from fastapi import APIRouter, Depends

from app.api.deps import get_ahorro_service, get_decisiones_service
from app.domain.alcance import Alcance

router = APIRouter(prefix="/decisiones", tags=["Decisiones"])


@router.get("/{no_contrato}/{cod_retail}")
async def listar(
    no_contrato: str,
    cod_retail: str,
    service=Depends(get_decisiones_service),
):
    return await service.listar(Alcance.contrato(no_contrato, cod_retail))

@router.get("/{no_contrato}/{cod_retail}/ahorro")
async def ahorro(
    no_contrato: str,
    cod_retail: str,
    desde: date | None = None,
    hasta: date | None = None,
    service=Depends(get_ahorro_service),
):
    """Ahorro acumulado del contrato por las recomendaciones aceptadas o ajustadas (HAR-18)."""
    return await service.acumulado(Alcance.contrato(no_contrato, cod_retail), desde, hasta)
