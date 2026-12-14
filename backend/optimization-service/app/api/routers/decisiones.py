from fastapi import APIRouter, Depends

from app.api.deps import get_current_token, get_decisiones_service

router = APIRouter(prefix="/decisiones", tags=["Decisiones"])


@router.get("/{no_contrato}/{cod_retail}")
async def listar(
    no_contrato: str,
    cod_retail: str,
    token: str = Depends(get_current_token),
    service=Depends(get_decisiones_service),
):
    return await service.listar(no_contrato, cod_retail, token)