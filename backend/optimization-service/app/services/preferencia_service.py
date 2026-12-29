"""Balance ahorro/confort de la vivienda (HAR-40).

El usuario elige con un deslizador entre máximo confort (1) y máximo ahorro (100). El valor se
guarda en preferenciaconfort y el motor de ventanas lo usa para decidir cuánto puede alejarse un
uso de su hora habitual y qué ahorro mínimo justifica proponer el cambio. Al cambiarlo se
recalculan las ventanas y las recomendaciones pendientes de hoy; las ya decididas se conservan.
"""
import logging

from app.domain.ventanas import Balance

logger = logging.getLogger(__name__)


class PreferenciaService:
    def __init__(self, repo, ventanas, recomendaciones):
        self.repo = repo
        self.ventanas = ventanas
        self.recomendaciones = recomendaciones

    def obtener(self, id_vivienda: int) -> dict:
        valor = self.repo.get_balance(id_vivienda)
        return {"idVivienda": id_vivienda, "elegido": valor is not None, "balance": Balance.de(valor).to_dict()}

    async def guardar(self, id_vivienda: int, valor: int, authorization: str) -> dict:
        self.repo.guardar_balance(id_vivienda, Balance.de(valor).valor)
        out = self.obtener(id_vivienda) | {"recalculado": False, "recomendaciones": None}
        try:
            vivienda, bloques, electros = await self.ventanas.user.contexto_usuario(id_vivienda, authorization)
            await self.ventanas.calcular_vivienda(vivienda, bloques, electros)
            recos = await self.recomendaciones.generar(vivienda)
            out |= {"recalculado": True, "recomendaciones": len(recos)}
        except Exception:
            # La preferencia ya quedó guardada: el cálculo diario la aplicará
            logger.exception("No se pudieron recalcular las recomendaciones de la vivienda %s", id_vivienda)
        return out
