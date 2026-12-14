# api/routers/oportunidades.py
from fastapi import APIRouter, Depends, Query
from app.api.deps import get_current_token, get_ventanas_service

router = APIRouter(prefix="/oportunidades", tags=["Oportunidades"])

@router.get("/{no_contrato}/{cod_retail}")
async def listar(
    no_contrato: str,
    cod_retail: str,
    id_electro: int = Query(None),
    limite: int = Query(10, ge=1, le=50),
    incluir_no_accionables: bool = Query(False),
    token: str = Depends(get_current_token),
    service = Depends(get_ventanas_service),
):
    return await service.listar_ranking(
        no_contrato, cod_retail, id_electro, limite, incluir_no_accionables, token
    )