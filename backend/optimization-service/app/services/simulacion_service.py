"""Simulación de una hora alternativa para una recomendación (HAR-36).

Usa los mismos datos que el ranking: el perfil semanal del electrodoméstico, la tarifa de la
ubicación de la vivienda y sus bloques de confort. Así el ahorro simulado es comparable con el
de la recomendación.
"""
from datetime import time

from app.core.exceptions import InvalidInputError, NotFoundError
from app.domain import ventanas as motor
from app.domain.alcance import Alcance
from app.services.ventanas_service import ahora_local

# Impiden ajustar a esa hora (mismas reglas duras que el ranking)
CONFORT = "CONFORT"
SOLAPA_USO = "SOLAPA_USO"
BLOQUEANTES = {CONFORT, SOLAPA_USO}
# Solo avisan
SIN_AHORRO = "SIN_AHORRO"
# No se pudo calcular el costo: la hora se acepta, pero sin cifras
SIN_UBICACION = "SIN_UBICACION"
SIN_TARIFA = "SIN_TARIFA"
SIN_USO = "SIN_USO"


def leer_hora(hora: str) -> time:
    try:
        t = time.fromisoformat(hora)
    except (TypeError, ValueError):
        raise InvalidInputError(f"Hora inválida: {hora!r}. Formato esperado HH:MM")
    if len(hora) != 5:
        raise InvalidInputError(f"Hora inválida: {hora!r}. Formato esperado HH:MM")
    return t


class SimulacionService:
    def __init__(self, repo, user, tariff):
        self.repo = repo
        self.user = user
        self.tariff = tariff

    async def simular(self, alcance: Alcance, id_recomendacion: int, hora: str, authorization: str | None = None):
        """Costo y ahorro del uso si empieza a `hora`, y si esa hora se puede elegir.

        authorization: token del usuario (rutas del usuario). Sin él se usan los endpoints internos.
        """
        nueva = leer_hora(hora)
        r = self.repo.get_recomendacion(id_recomendacion)
        if r is None or not alcance.incluye(r):
            donde = "la vivienda" if alcance.id_vivienda is not None else "el contrato"
            raise NotFoundError(f"Recomendación {id_recomendacion} no encontrada para {donde}")

        sugerida = r.hora_inicio_sugerida.hour
        base = {
            "id_recomendacion": id_recomendacion,
            "hora": hora,
            "hora_sugerida": motor.hh(sugerida),
            "hora_actual": None,
            "calculada": False,
            "valida": True,
            "restricciones_aplicadas": [],
        }
        ventana = self.repo.get_ventana(r)
        if ventana is None:
            return base | {"restricciones_aplicadas": [SIN_USO]}
        actual = ventana.hora_actual.hour
        base["hora_actual"] = motor.hh(actual)

        contexto = await self._contexto(r.id_vivienda, authorization)
        if contexto is None:
            return base | {"restricciones_aplicadas": [SIN_UBICACION]}
        vivienda, bloques, electros = contexto
        if not (vivienda.get("idZona") and vivienda.get("codMercado") and vivienda.get("estrato")):
            return base | {"restricciones_aplicadas": [SIN_UBICACION]}
        hoy = ahora_local().date()
        tarifa = await self.tariff.get_tarifa_ubicacion(
            vivienda["idZona"], vivienda["codMercado"], vivienda["estrato"], hoy
        )
        if tarifa is None:
            return base | {"restricciones_aplicadas": [SIN_TARIFA]}
        electro = next((e for e in electros if e["id"] == r.id_electro and e.get("activo", True)), None)
        sim = electro and motor.simular(
            electro.get("perfilSemanal") or [],
            tarifa["precios"],
            motor.horas_bloqueadas(bloques),
            actual,
            sugerida,
            nueva.hour,
            ventana.dias_semana or [],
        )
        if not sim:
            # El horario del aparato cambió desde el cálculo: se verá en el próximo
            return base | {"restricciones_aplicadas": [SIN_USO]}

        restricciones = []
        if sim.dias_confort:
            restricciones.append(CONFORT)
        if sim.dias_solapa:
            restricciones.append(SOLAPA_USO)
        if sim.ahorro_uso <= 1e-6:
            restricciones.append(SIN_AHORRO)
        return base | {
            "calculada": True,
            "valida": not BLOQUEANTES & set(restricciones),
            "restricciones_aplicadas": restricciones,
            "dias": sim.dias,
            "dias_en_confort": sim.dias_confort,
            "dias_con_otro_uso": sim.dias_solapa,
            "duracion_horas": sim.duracion,
            "kwh_uso": round(sim.kwh, 4),
            "tarifa_mes": tarifa["mes"],
            "costo_actual_cop": round(sim.costo_actual, 2),
            "costo_sugerido_cop": round(sim.costo_sugerido, 2),
            "costo_simulado_cop": round(sim.costo_nuevo, 2),
            "ahorro_uso_cop": round(sim.ahorro_uso, 2),
            "ahorro_mensual_cop": round(sim.ahorro_mes, 2),
            # > 0: la hora elegida es más cara que la sugerida
            "diferencia_vs_sugerida_cop": round(sim.costo_nuevo - sim.costo_sugerido, 2),
            # Compatibilidad con la respuesta anterior (el nombre viene de la tabla, va en COP)
            "ahorro_estimado_eur": round(sim.ahorro_uso, 2),
        }

    async def _contexto(self, id_vivienda: int, authorization: str | None):
        """(vivienda, bloques, electrodomésticos) o None si la vivienda no tiene ubicación tarifaria."""
        if authorization:
            return await self.user.contexto_usuario(id_vivienda, authorization)
        for c in await self.user.listar_viviendas():
            if c["vivienda"]["id"] == id_vivienda:
                return c["vivienda"], c["bloques"], await self.user.estimacion_interna(id_vivienda)
        return None
