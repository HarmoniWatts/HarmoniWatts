"""Ahorro acumulado por seguir las recomendaciones (HAR-18).

Cada recomendación aceptada es un uso movido de la hora habitual a la sugerida. Su ahorro es el
de la ventana con la tarifa de la vivienda (recomendacion.ahorro_estimado_eur, en COP). Si el
usuario ajustó la hora, cuenta el ahorro simulado a esa hora (decision.valor_ajustado_ahorro),
que puede ser negativo si eligió una hora más cara que la habitual.

Es una estimación: compara contra la hora habitual declarada, no contra lo que midió el medidor.
"""
from datetime import date

from app.domain.alcance import Alcance
from app.services.ventanas_service import ahora_local

APLICADAS = ("aceptar", "ajustar")


class AhorroService:
    def __init__(self, repo):
        self.repo = repo

    async def acumulado(self, alcance: Alcance, desde: date | None = None, hasta: date | None = None) -> dict:
        hasta = hasta or ahora_local().date()
        filas = self.repo.decisiones_del_periodo(alcance, desde, hasta)

        total, kwh = 0.0, 0.0
        cuentas = {"aceptar": 0, "ajustar": 0, "rechazar": 0}
        por_mes: dict[str, dict] = {}
        por_electro: dict[int, dict] = {}
        for d, r, v in filas:
            cuentas[d.decision] = cuentas.get(d.decision, 0) + 1
            if d.decision not in APLICADAS:
                continue
            ahorro = self._ahorro(d, r)
            total += ahorro
            kwh += float(v.kwh_estimado or 0) if v is not None else 0.0
            mes = r.fecha_propuesta.strftime("%Y-%m")
            m = por_mes.setdefault(mes, {"mes": mes, "ahorro_cop": 0.0, "usos": 0})
            m["ahorro_cop"] += ahorro
            m["usos"] += 1
            e = por_electro.setdefault(
                r.id_electro,
                {"id_electro": r.id_electro, "nombre_electro": v.nombre_electro if v else None, "ahorro_cop": 0.0, "usos": 0},
            )
            e["ahorro_cop"] += ahorro
            e["usos"] += 1

        for fila in (*por_mes.values(), *por_electro.values()):
            fila["ahorro_cop"] = round(fila["ahorro_cop"], 2)
        return {
            "desde": desde.isoformat() if desde else None,
            "hasta": hasta.isoformat(),
            "ahorro_total_cop": round(total, 2),
            "kwh_desplazados": round(kwh, 4),
            "usos_optimizados": cuentas["aceptar"] + cuentas["ajustar"],
            "decisiones": {
                "aceptadas": cuentas["aceptar"],
                "ajustadas": cuentas["ajustar"],
                "rechazadas": cuentas["rechazar"],
            },
            "por_mes": sorted(por_mes.values(), key=lambda m: m["mes"]),
            "por_electro": sorted(por_electro.values(), key=lambda e: (-e["ahorro_cop"], e["id_electro"])),
            "base_comparacion": "hora_habitual",
        }

    @staticmethod
    def _ahorro(d, r) -> float:
        if d.decision == "ajustar" and d.valor_ajustado_ahorro is not None:
            return float(d.valor_ajustado_ahorro)
        return float(r.ahorro_estimado_eur or 0)
