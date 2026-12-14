from fastapi import APIRouter, Depends, Query

from app.api.deps import get_current_token, get_plan_service

router = APIRouter(prefix="/plan", tags=["Plan horario"])


@router.get("/{no_contrato}/{cod_retail}")
async def obtener(
    no_contrato: str,
    cod_retail: str,
    fecha: str = Query(...),
    token: str = Depends(get_current_token),
    service=Depends(get_plan_service),
):
    return await service.obtener(no_contrato, cod_retail, fecha, token)