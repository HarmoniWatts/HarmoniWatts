from datetime import date, datetime, time
from decimal import Decimal

from app.domain.models import VentanaOportunidad
from app.config import settings

class VentanasService:
    def __init__(self, user, tariff, prediction, pg_repo, mongo_repo):
        self.user = user
        self.tariff = tariff
        self.prediction = prediction
        self.pg_repo = pg_repo
        self.mongo_repo = mongo_repo

    async def calcular(self, no_contrato: str, cod_retail: str):
        # 1) Resolver contexto desde user-service
        ctx = await self.user.resolver_contexto(no_contrato, cod_retail)
        id_cliente = ctx["id_cliente"]
        id_vivienda = ctx["id_vivienda"]
        serie_medidor = ctx.get("serie_medidor")
        electrodomesticos = ctx["electrodomesticos"]

        balance = await self.user.get_balance_ahorro_confort(no_contrato, cod_retail)
        precios = await self.tariff.get_precios_dia(
            no_contrato, cod_retail, date.today().isoformat(), ctx.get("cs_kwh_mes")
        )
        prediccion = await self.prediction.get_consumo_horario(
            no_contrato, cod_retail, settings.HORIZONTE_HORAS, id_cliente
        )

        ventanas, descartadas = [], []
        for e in electrodomesticos:
            id_electro = e.get("id", e.get("id_electro"))
            if not (e.get("esDesplazable", e.get("es_desplazable", False))):
                descartadas.append({"id_electro": id_electro, "motivo": "electrodomestico_fijo"})
                continue
            v = await self._calcular_ventana(e, precios, prediccion, balance)
            if v:
                # enriquecer con clave de negocio
                v.no_contrato = no_contrato
                v.cod_comercializadora = cod_retail
                v.id_cliente = id_cliente
                v.serie_medidor = serie_medidor
                v.id_vivienda = id_vivienda
                ventanas.append(v)
            else:
                descartadas.append({"id_electro": id_electro, "motivo": "sin_ventana_compatible"})

        # 2) PostgreSQL: vigentes del día (reemplaza)
        self.pg_repo.delete_ventanas_del_dia(no_contrato, cod_retail, date.today())
        for v in ventanas:
            self.pg_repo.save(v)

        # 3) MongoDB: histórico completo
        await self.mongo_repo.log_ventanas(
            no_contrato=no_contrato,
            cod_comercializadora=cod_retail,
            id_cliente=id_cliente,
            serie_medidor=serie_medidor,
            id_vivienda=id_vivienda,
            fecha=date.today().isoformat(),
            ventanas=[self._to_dict(v) for v in ventanas],
            descartadas=descartadas,
            balance_usado=balance,
            modelo_usado="voraz_v1",
        )
        return ventanas

    async def listar_ranking(
        self,
        no_contrato: str,
        cod_retail: str,
        id_electro: int | None,
        limite: int,
        incluir_no_accionables: bool,
    ):
        ventanas = self.pg_repo.listar_ventanas(no_contrato, cod_retail, id_electro)
        if not incluir_no_accionables:
            ventanas = [v for v in ventanas if not v.confort_comprometido]
        return [
            self._to_dict(v) | {"id_ventana": v.id_ventana}
            for v in ventanas[:limite]
        ]

    async def _calcular_ventana(
        self,
        electrodomestico: dict,
        precios: list[float | None],
        prediccion: list[float],
        balance: int,
    ):
        # precios: 24 valores (índice = hora del día), None si la hora no tiene precio.
        # prediccion: consumo estimado en kWh por hora; puede venir vacía.
        horas_con_precio = [h for h, p in enumerate(precios) if p is not None]
        if not horas_con_precio:
            return None

        prediction_values = list(prediccion[: len(precios)])
        prediction_values += [0.0] * (len(precios) - len(prediction_values))

        habitual_hour = electrodomestico.get("horaHabitual", electrodomestico.get("horarioHabitual"))
        habitual_index = self._parse_hour(habitual_hour)
        best_index = min(horas_con_precio, key=lambda i: precios[i] * (1 + prediction_values[i]))

        habitual_price = precios[habitual_index]
        if habitual_price is None:
            # Sin precio en la hora habitual no se puede estimar el ahorro.
            return None
        best_price = precios[best_index]
        potencia_w = electrodomestico.get("potenciaW", electrodomestico.get("potencia_w")) or 1000
        kwh = float(potencia_w) / 1000
        ahorro = max(0.0, (habitual_price - best_price) * kwh)
        ahorro_pct = ((habitual_price - best_price) / habitual_price * 100) if habitual_price else 0.0

        max_shift = int(
            electrodomestico.get("horasDesplazables", electrodomestico.get("horas_desplazables"))
            or settings.HORAS_DESPLAZABLES_DEFAULT
        )
        confort_restricted = habitual_index == best_index or max_shift <= 0
        balance_value = max(0, min(100, int(balance)))
        ahorro_score = max(0.0, min(1.0, ahorro_pct / 100))
        confort_score = 0.0 if confort_restricted else 1.0
        puntuacion = ((100 - balance_value) / 100 * confort_score + balance_value / 100 * ahorro_score)

        return VentanaOportunidad(
            id_electro=electrodomestico.get("id", electrodomestico.get("id_electro")),
            nombre_electro=electrodomestico.get("nombre"),
            fecha_calculo=date.today(),
            hora_inicio=time(best_index % 24),
            hora_fin=time((best_index + 1) % 24),
            dias_semana=[date.today().strftime("%A").lower()],
            costo_uso_actual_cop=Decimal(str(round(habitual_price * kwh, 2))),
            costo_ventana_cop=Decimal(str(round(best_price * kwh, 2))),
            ahorro_cop=Decimal(str(round(ahorro, 2))),
            ahorro_pct=Decimal(str(round(ahorro_pct, 2))),
            kwh_estimado=Decimal(str(round(kwh, 4))),
            impacto_confort="alto" if confort_restricted else "bajo",
            confort_comprometido=confort_restricted,
            motivo_confort="Sin desplazamiento compatible" if confort_restricted else None,
            puntuacion=Decimal(str(round(puntuacion, 4))),
            balance_usado=balance_value,
            es_estimado=True,
        )

    @staticmethod
    def _parse_hour(value) -> int:
        if isinstance(value, (int, float)):
            return int(value) % 24
        if isinstance(value, str):
            try:
                return int(value.strip().split(":")[0]) % 24
            except (TypeError, ValueError):
                return 0
        if isinstance(value, time):
            return value.hour
        return 0

    def _to_dict(self, v: VentanaOportunidad) -> dict:
        return {
            "id_electro": v.id_electro,
            "nombre_electro": v.nombre_electro,
            "hora_inicio": v.hora_inicio.strftime("%H:%M"),
            "hora_fin": v.hora_fin.strftime("%H:%M"),
            "dias_semana": v.dias_semana,
            "ahorro_cop": float(v.ahorro_cop),
            "ahorro_pct": float(v.ahorro_pct),
            "impacto_confort": v.impacto_confort,
            "confort_comprometido": v.confort_comprometido,
            "motivo_confort": v.motivo_confort,
            "puntuacion": float(v.puntuacion),
        }