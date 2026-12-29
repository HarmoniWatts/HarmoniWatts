# services/periodos_service.py
"""Períodos críticos (HAR-30): horas del día con el precio en el 20 % más caro, agrupadas en franjas."""
from datetime import date

from app.services.ventanas_service import ahora_local


class PeriodosService:
    def __init__(self, user=None, tariff=None, repo=None, mongo=None):
        self.user = user
        self.tariff = tariff
        self.repo = repo
        self.mongo = mongo

    def detectar(self, precios: list[float | None]):
        """precios: 24 valores indexados por hora del día (None = sin precio)."""
        umbral = self._calcular_umbral(precios)
        numeric = [p for p in precios if p is not None]
        promedio = sum(numeric) / len(numeric) if numeric else 0.0
        # Además del percentil 80, por encima del promedio del día: con tarifas por franjas
        # (valle, media, punta) los empates dejaban la franja media dentro del percentil, y una
        # tarifa plana no tiene horas críticas.
        periodos = [
            {"hora": hora, "precio": precio}
            for hora, precio in enumerate(precios)
            if precio is not None and precio >= umbral and precio > promedio
        ]
        return self._agrupar(periodos)

    async def listar(self, no_contrato: str, cod_retail: str):
        ctx = await self.user.resolver_contexto(no_contrato, cod_retail)
        precios = await self.tariff.get_precios_dia(
            no_contrato, cod_retail, date.today().isoformat(), ctx.get("cs_kwh_mes")
        )
        return self.detectar(precios)

    async def listar_usuario(self, id_vivienda: int, authorization: str, fecha: date | None = None) -> dict:
        """Franjas caras de hoy para la vivienda del usuario, con la tarifa de su ubicación."""
        vivienda = await self.user.vivienda_usuario(id_vivienda, authorization)
        fecha = fecha or ahora_local().date()
        base = {"idVivienda": id_vivienda, "fecha": fecha.isoformat(), "disponible": False, "motivo": None,
                "tarifa": None, "periodos": []}
        if not (vivienda.get("idZona") and vivienda.get("codMercado") and vivienda.get("estrato")):
            return base | {"motivo": "SIN_UBICACION"}
        tarifa = await self.tariff.get_tarifa_ubicacion(
            vivienda["idZona"], vivienda["codMercado"], vivienda["estrato"], fecha
        )
        if tarifa is None:
            return base | {"motivo": "SIN_TARIFA"}
        precios = tarifa["precios"]
        promedio = sum(precios) / len(precios)
        periodos = [
            {
                "horaInicio": f"{p['hora_inicio']:02d}:00",
                "horaFin": f"{p['hora_fin'] % 24:02d}:00",
                "horas": p["hora_fin"] - p["hora_inicio"],
                "precioPromedio": round(p["precio_promedio"], 2),
                "sobrePromedioPct": round((p["precio_promedio"] / promedio - 1) * 100, 1) if promedio else 0,
            }
            for p in self.detectar(precios)
        ]
        return base | {
            "disponible": True,
            "tarifa": {
                "mes": tarifa["mes"],
                "estimada": tarifa.get("estimada", False),
                "vigente": tarifa["mes"] == fecha.strftime("%Y-%m"),
                "precioMin": round(min(precios), 2),
                "precioMax": round(max(precios), 2),
                "precioPromedio": round(promedio, 2),
            },
            "precios": [round(p, 2) for p in precios],
            "periodos": periodos,
        }

    def _calcular_umbral(self, precios: list[float | None]) -> float:
        numeric = [p for p in precios if p is not None]
        if not numeric:
            return 0.0
        return sorted(numeric)[max(0, int(len(numeric) * 0.8) - 1)]

    def _agrupar(self, periodos):
        if not periodos:
            return []
        result = []
        inicio = fin = periodos[0]["hora"]
        precios = [periodos[0]["precio"]]
        for periodo in periodos[1:]:
            if periodo["hora"] == fin + 1:
                fin = periodo["hora"]
                precios.append(periodo["precio"])
            else:
                result.append({"hora_inicio": inicio, "hora_fin": fin + 1, "precio_promedio": sum(precios) / len(precios)})
                inicio = fin = periodo["hora"]
                precios = [periodo["precio"]]
        result.append({"hora_inicio": inicio, "hora_fin": fin + 1, "precio_promedio": sum(precios) / len(precios)})
        return result
