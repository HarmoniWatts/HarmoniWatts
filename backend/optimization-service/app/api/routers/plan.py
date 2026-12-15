from fastapi import APIRouter, Depends, Query

from app.api.deps import get_plan_service

router = APIRouter(prefix="/plan", tags=["Plan horario"])


@router.get("/{no_contrato}/{cod_retail}")
async def obtener(
    no_contrato: str,
    cod_retail: str,
    fecha: str = Query(...),
    service=Depends(get_plan_service),
):
    return await service.obtener(no_contrato, cod_retail, fecha)