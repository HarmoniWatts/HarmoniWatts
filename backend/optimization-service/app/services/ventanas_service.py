import asyncio
import logging
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import httpx

from app.config import settings
from app.core.exceptions import NotFoundError
from app.domain import ventanas as motor
from app.domain.models import VentanaOportunidad

logger = logging.getLogger(__name__)


def ahora_local() -> datetime:
    return datetime.now(ZoneInfo(settings.TZ))


class VentanasService:
    """Cruza el perfil de consumo, la tarifa, el confort y la predicción de una vivienda (HAR-29)."""

    def __init__(self, user, tariff, prediction, pg_repo=None, mongo_repo=None):
        self.user = user
        self.tariff = tariff
        self.prediction = prediction
        self.pg_repo = pg_repo
        self.mongo_repo = mongo_repo

    async def ranking_usuario(self, id_vivienda: int, authorization: str) -> dict:
        """Ranking calculado en el momento: refleja siempre la tarifa, la predicción, el confort y el balance vigentes."""
        (vivienda, bloques, electros), balance = await asyncio.gather(
            self.user.contexto_usuario(id_vivienda, authorization),
            self._balance(id_vivienda, lambda: self.user.preferencias_usuario(id_vivienda, authorization)),
        )
        return await self.ranking(vivienda, bloques, electros, balance=balance)

    @staticmethod
    async def _balance(id_vivienda: int, leer) -> int:
        """Balance ahorro/confort de la vivienda (HAR-40). Es una preferencia: si no se puede leer,
        se calcula con el valor por defecto en lugar de dejar al usuario sin recomendaciones."""
        try:
            return max(1, min(100, int((await leer())["balanceAhorroConfort"])))
        except (httpx.HTTPError, NotFoundError, KeyError, TypeError, ValueError) as exc:
            logger.warning("Balance de la vivienda %s no disponible (%s): se usa %s",
                           id_vivienda, type(exc).__name__, settings.BALANCE_AHORRO_CONFORT_DEFAULT)
            return settings.BALANCE_AHORRO_CONFORT_DEFAULT

    async def ranking(
        self,
        vivienda: dict,
        bloques: list[dict],
        electros: list[dict],
        ahora: datetime | None = None,
        balance: int | None = None,
    ):
        ahora = ahora or ahora_local()
        balance = settings.BALANCE_AHORRO_CONFORT_DEFAULT if balance is None else max(1, min(100, int(balance)))
        base = {
            "idVivienda": vivienda["id"],
            "generadoEn": ahora.isoformat(timespec="seconds"),
            "balanceAhorroConfort": balance,
            "disponible": False,
            "motivo": None,
            "tarifa": None,
            "prediccionUsada": False,
            "horariosConfort": len(bloques),
            "ahorroMensualCop": 0,
            "oportunidades": [],
            "descartados": [],
        }
        if not (vivienda.get("idZona") and vivienda.get("codMercado") and vivienda.get("estrato")):
            return base | {"motivo": "SIN_UBICACION"}
        tarifa = await self.tariff.get_tarifa_ubicacion(
            vivienda["idZona"], vivienda["codMercado"], vivienda["estrato"], ahora.date()
        )
        if tarifa is None:
            return base | {"motivo": "SIN_TARIFA"}
        demanda = None
        if vivienda.get("numeroContrato") and vivienda.get("codComercializadora"):
            demanda = await self.prediction.get_demanda_por_hora(
                vivienda["numeroContrato"], vivienda["codComercializadora"]
            )

        precios = tarifa["precios"]
        bloqueadas = motor.horas_bloqueadas(bloques)
        oportunidades, descartados = [], []
        for e in electros:
            if not e.get("activo", True):
                continue
            res = self._calcular(e, precios, bloqueadas, demanda)
            datos = {"idElectro": e["id"], "nombre": e["nombre"], "tipoCodigo": e.get("tipoCodigo")}
            if res.motivo:
                descartados.append(datos | {"motivo": res.motivo})
            else:
                oportunidades.append(datos | self._oportunidad(res, ahora))
        self._puntuar(oportunidades, balance)
        oportunidades.sort(key=lambda o: (-o["puntuacion"], -o["ahorroMensualCop"], o["idElectro"]))
        for i, o in enumerate(oportunidades, 1):
            o["posicion"] = i
        # Primero los que el usuario puede resolver (completar el horario o cambiar el confort)
        orden = [motor.SIN_HORARIO, motor.CONFORT, motor.MEJOR_HORA, motor.USO_CONTINUO, motor.NO_OPTIMIZABLE]
        descartados.sort(key=lambda d: orden.index(d["motivo"]))
        return base | {
            "disponible": True,
            "tarifa": {
                "mes": tarifa["mes"],
                "vigente": tarifa["mes"] == ahora.strftime("%Y-%m"),
                "precioMin": round(min(precios), 2),
                "precioMax": round(max(precios), 2),
            },
            "prediccionUsada": demanda is not None,
            "ahorroMensualCop": round(sum(o["ahorroMensualCop"] for o in oportunidades), 2),
            "oportunidades": oportunidades,
            "descartados": descartados,
        }

    @staticmethod
    def _puntuar(oportunidades: list[dict], balance: int) -> None:
        """Puntuación de cada oportunidad según el balance (HAR-40): ordena el ranking."""
        mayor = max((o["ahorroMensualCop"] for o in oportunidades), default=0)
        for o in oportunidades:
            relativo = o["ahorroMensualCop"] / mayor if mayor > 0 else 0.0
            o["puntuacion"] = round(motor.puntuacion(relativo, o["desplazamientoHoras"], balance), 4)

    @staticmethod
    def _calcular(e: dict, precios, bloqueadas, demanda) -> motor.Resultado:
        if not e.get("optimizable"):
            return motor.Resultado(motivo=motor.NO_OPTIMIZABLE)
        # 0 h = sin franjas ni potencia; 168 h = potencia sin franjas («siempre encendido»)
        if not 0 < (e.get("horasSemana") or 0) < motor.HORAS_SEMANA:
            return motor.Resultado(motivo=motor.SIN_HORARIO)
        return motor.calcular(e["perfilSemanal"], precios, bloqueadas, demanda)

    @staticmethod
    def _oportunidad(res: motor.Resultado, ahora: datetime) -> dict:
        v, inicio = motor.proxima(res.ventanas, ahora)
        return {
            "ahorroMensualCop": round(res.ahorro_mes, 2),
            "ahorroPct": round(res.ahorro_mes / res.costo_mes * 100, 2) if res.costo_mes else 0,
            "costoMensualCop": round(res.costo_mes, 2),
            "desplazamientoHoras": round(res.desplazamiento, 2),
            "proxima": {
                "inicio": inicio.isoformat(),
                "duracionHoras": v.duracion,
                "horaActual": motor.hh(v.actual),
                "horaInicio": motor.hh(v.sugerida),
                "horaFin": motor.hh(v.sugerida + v.duracion),
                "kwh": round(v.kwh, 4),
                "costoActualCop": round(v.costo_actual, 2),
                "costoCop": round(v.costo_sugerido, 2),
                "ahorroCop": round(v.ahorro, 2),
            },
            "ventanas": motor.agrupar(res.ventanas),
        }

    # ------------------------------------------------------------------
    # Cálculo diario (batch, eventos y /recalcular): se guarda en PostgreSQL y MongoDB
    # ------------------------------------------------------------------
    async def vivienda_de_contrato(self, no_contrato: str, cod_retail: str) -> dict:
        """{vivienda, bloques} del contrato, entre las viviendas con ubicación tarifaria."""
        for c in await self.user.listar_viviendas():
            v = c["vivienda"]
            if v.get("numeroContrato") == no_contrato and v.get("codComercializadora") == cod_retail:
                return c
        raise NotFoundError(f"No hay vivienda con ubicación tarifaria y contrato {no_contrato}/{cod_retail}")

    async def calcular(self, no_contrato: str, cod_retail: str) -> list[VentanaOportunidad]:
        c = await self.vivienda_de_contrato(no_contrato, cod_retail)
        return await self.calcular_vivienda(c["vivienda"], c["bloques"])

    async def calcular_vivienda(self, vivienda: dict, bloques: list[dict]) -> list[VentanaOportunidad]:
        ahora = ahora_local()
        electros, balance = await asyncio.gather(
            self.user.estimacion_interna(vivienda["id"]),
            self._balance(vivienda["id"], lambda: self.user.preferencias_interna(vivienda["id"])),
        )
        r = await self.ranking(vivienda, bloques, electros, ahora, balance)
        filas = [self._fila(o, vivienda, ahora, balance) for o in r["oportunidades"]]
        self.pg_repo.reemplazar_ventanas_del_dia(vivienda["id"], ahora.date(), filas)
        await self.mongo_repo.log_ranking(r, vivienda)
        return filas

    @staticmethod
    def _fila(o: dict, vivienda: dict, ahora: datetime, balance: int) -> VentanaOportunidad:
        p = o["proxima"]
        return VentanaOportunidad(
            no_contrato=vivienda.get("numeroContrato"),
            cod_comercializadora=vivienda.get("codComercializadora"),
            id_vivienda=vivienda["id"],
            id_electro=o["idElectro"],
            nombre_electro=o["nombre"],
            fecha_calculo=ahora.date(),
            hora_actual=datetime.strptime(p["horaActual"], "%H:%M").time(),
            hora_inicio=datetime.strptime(p["horaInicio"], "%H:%M").time(),
            hora_fin=datetime.strptime(p["horaFin"], "%H:%M").time(),
            dias_semana=sorted({d for v in o["ventanas"] for d in v["dias"]}),
            costo_uso_actual_cop=Decimal(str(p["costoActualCop"])),
            costo_ventana_cop=Decimal(str(p["costoCop"])),
            ahorro_cop=Decimal(str(p["ahorroCop"])),
            ahorro_mensual_cop=Decimal(str(o["ahorroMensualCop"])),
            ahorro_pct=Decimal(str(o["ahorroPct"])),
            kwh_estimado=Decimal(str(p["kwh"])),
            posicion=o["posicion"],
            puntuacion=Decimal(str(o["puntuacion"])),
            balance_usado=balance,
            generado_en=ahora,
        )

    async def listar_ranking(self, no_contrato: str, cod_retail: str, id_electro: int | None, limite: int):
        """Último cálculo diario guardado hoy."""
        filas = self.pg_repo.listar_ventanas(no_contrato, cod_retail, id_electro, ahora_local().date())
        return [
            {
                "id_ventana": v.id_ventana,
                "posicion": v.posicion,
                "id_electro": v.id_electro,
                "nombre_electro": v.nombre_electro,
                "hora_actual": v.hora_actual.strftime("%H:%M"),
                "hora_inicio": v.hora_inicio.strftime("%H:%M"),
                "hora_fin": v.hora_fin.strftime("%H:%M"),
                "dias_semana": v.dias_semana,
                "ahorro_cop": float(v.ahorro_cop),
                "ahorro_mensual_cop": float(v.ahorro_mensual_cop),
                "ahorro_pct": float(v.ahorro_pct),
                "puntuacion": float(v.puntuacion) if v.puntuacion is not None else None,
                "balance_usado": v.balance_usado,
            }
            for v in filas[:limite]
        ]
