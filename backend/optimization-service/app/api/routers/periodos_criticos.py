from fastapi import APIRouter, Depends

from app.api.deps import get_periodos_service

router = APIRouter(prefix="/periodos-criticos", tags=["Periodos criticos"])


@router.get("/{no_contrato}/{cod_retail}")
async def listar(
    no_contrato: str,
    cod_retail: str,
    service=Depends(get_periodos_service),
):
    return await service.listar(no_contrato, cod_retail)