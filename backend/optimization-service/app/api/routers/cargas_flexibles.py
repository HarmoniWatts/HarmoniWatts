from fastapi import APIRouter, Depends

from app.api.deps import get_cargas_service

router = APIRouter(prefix="/cargas-flexibles", tags=["Cargas flexibles"])


@router.get("/{no_contrato}/{cod_retail}")
async def listar(
    no_contrato: str,
    cod_retail: str,
    service=Depends(get_cargas_service),
):
    return await service.listar(no_contrato, cod_retail)