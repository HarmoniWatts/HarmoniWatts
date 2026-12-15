# api/routers/viviendas.py
from fastapi import APIRouter, Depends, Path

from app.api.deps import get_ranking_service, token_usuario

router = APIRouter(prefix="/viviendas", tags=["Oportunidades de la vivienda"])


@router.get("/{id_vivienda}/oportunidades")
async def oportunidades(
    id_vivienda: int = Path(ge=1),
    authorization: str = Depends(token_usuario),
    service=Depends(get_ranking_service),
):
    """Ranking de ventanas de oportunidad de una vivienda del usuario (HAR-29)."""
    return await service.ranking_usuario(id_vivienda, authorization)
