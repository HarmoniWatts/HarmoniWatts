# api/routers/oportunidades.py
from fastapi import APIRouter, Depends, Query

from app.api.deps import get_ventanas_service
from app.tasks.recalculo import recalcular_contrato

router = APIRouter(prefix="/oportunidades", tags=["Oportunidades"])


@router.get("/{no_contrato}/{cod_retail}")
async def listar(
    no_contrato: str,
    cod_retail: str,
    id_electro: int | None = Query(None),
    limite: int = Query(10, ge=1, le=50),
    incluir_no_accionables: bool = Query(False),
    service=Depends(get_ventanas_service),
):
    return await service.listar_ranking(
        no_contrato, cod_retail, id_electro, limite, incluir_no_accionables
    )


@router.post("/{no_contrato}/{cod_retail}/recalcular")
async def recalcular(no_contrato: str, cod_retail: str):
    """Recalcula ya las ventanas y recomendaciones del contrato, sin esperar al batch."""
    return await recalcular_contrato(no_contrato, cod_retail)
