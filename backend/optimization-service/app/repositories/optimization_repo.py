from datetime import date, datetime

from sqlalchemy import and_

from app.domain.alcance import Alcance
from app.domain.models import (
    VentanaOportunidad,
    Recomendacion,
    DecisionRecomendacion,
    ClasificacionCarga,
    PlanHorario,
    PreferenciaConfort,
)


class OptimizationRepo:
    def __init__(self, db, mongo=None):
        self.db = db
        self.mongo = mongo

    def _commit(self):
        try:
            self.db.commit()
        except Exception:
            # Sin rollback la sesión queda inválida y las operaciones siguientes
            # fallan con PendingRollbackError.
            self.db.rollback()
            raise

    def reemplazar_ventanas_del_dia(self, id_vivienda: int, fecha: date, ventanas: list[VentanaOportunidad]):
        """En una sola transacción: si algo falla se conserva el cálculo anterior."""
        self.db.query(VentanaOportunidad).filter(
            VentanaOportunidad.id_vivienda == id_vivienda,
            VentanaOportunidad.fecha_calculo == fecha,
        ).delete(synchronize_session=False)
        self.db.add_all(ventanas)
        self._commit()

    def get_balance(self, id_vivienda: int) -> int | None:
        """preferenciaconfort.balance_ahorro_confort de la vivienda (HAR-40); None si no lo ha elegido."""
        p = self.db.query(PreferenciaConfort).filter(PreferenciaConfort.id_vivienda == id_vivienda).one_or_none()
        return p.balance_ahorro_confort if p else None

    def guardar_balance(self, id_vivienda: int, balance: int) -> PreferenciaConfort:
        p = self.db.query(PreferenciaConfort).filter(PreferenciaConfort.id_vivienda == id_vivienda).one_or_none()
        if p is None:
            p = PreferenciaConfort(id_vivienda=id_vivienda, balance_ahorro_confort=balance)
            self.db.add(p)
        else:
            p.balance_ahorro_confort = balance
            p.fecha_actualizacion = datetime.utcnow()
        self._commit()
        return p

    def hay_ventanas(self, fecha: date) -> bool:
        return self.db.query(VentanaOportunidad.id_ventana).filter_by(fecha_calculo=fecha).first() is not None

    def save(self, entity):
        self.db.add(entity)
        self._commit()
        self.db.refresh(entity)
        return entity

    def listar_ventanas(self, no_contrato: str, cod_comercializadora: str, id_electro=None, fecha: date | None = None):
        query = self.db.query(VentanaOportunidad).filter(
            VentanaOportunidad.no_contrato == no_contrato,
            VentanaOportunidad.cod_comercializadora == cod_comercializadora,
        )
        if id_electro is not None:
            query = query.filter(VentanaOportunidad.id_electro == id_electro)
        if fecha is not None:
            query = query.filter(VentanaOportunidad.fecha_calculo == fecha)
        return query.order_by(VentanaOportunidad.fecha_calculo.desc(), VentanaOportunidad.posicion).all()

    def listar_ventanas_vivienda(self, id_vivienda: int, fecha: date) -> list[VentanaOportunidad]:
        return (
            self.db.query(VentanaOportunidad)
            .filter(VentanaOportunidad.id_vivienda == id_vivienda, VentanaOportunidad.fecha_calculo == fecha)
            .order_by(VentanaOportunidad.posicion)
            .all()
        )

    def delete_recomendaciones_pendientes(self, id_vivienda: int, fecha: date):
        # Solo las pendientes: las ya aceptadas/rechazadas conservan su decisión.
        self.db.query(Recomendacion).filter(
            Recomendacion.id_vivienda == id_vivienda,
            Recomendacion.fecha_propuesta == fecha,
            Recomendacion.estado == "pendiente",
        ).delete(synchronize_session=False)
        self._commit()

    def electros_decididos(self, id_vivienda: int, fecha: date) -> set[int]:
        """Electrodomésticos cuya recomendación del día ya se aceptó o descartó."""
        return {
            id_electro
            for (id_electro,) in self.db.query(Recomendacion.id_electro).filter(
                Recomendacion.id_vivienda == id_vivienda,
                Recomendacion.fecha_propuesta == fecha,
                Recomendacion.estado != "pendiente",
            )
        }

    # ------------------------------------------------------------------
    # Recomendaciones y decisiones
    # ------------------------------------------------------------------
    def get_recomendacion(self, id_recomendacion: int) -> Recomendacion | None:
        return self.db.get(Recomendacion, id_recomendacion)

    def listar_recomendaciones_vivienda(self, id_vivienda: int, fecha: date, estado: str | None = None):
        """[(Recomendacion, VentanaOportunidad | None, DecisionRecomendacion | None)] del día.

        La ventana aporta el nombre del electrodoméstico, la hora habitual y el ahorro mensual.
        """
        query = (
            self.db.query(Recomendacion, VentanaOportunidad, DecisionRecomendacion)
            .outerjoin(
                VentanaOportunidad,
                and_(
                    VentanaOportunidad.id_vivienda == Recomendacion.id_vivienda,
                    VentanaOportunidad.id_electro == Recomendacion.id_electro,
                    VentanaOportunidad.fecha_calculo == Recomendacion.fecha_propuesta,
                ),
            )
            .outerjoin(DecisionRecomendacion, DecisionRecomendacion.id_recomendacion == Recomendacion.id_recomendacion)
            .filter(Recomendacion.id_vivienda == id_vivienda, Recomendacion.fecha_propuesta == fecha)
        )
        if estado:
            query = query.filter(Recomendacion.estado == estado)
        return query.order_by(Recomendacion.prioridad.asc(), Recomendacion.id_recomendacion.asc()).all()

    def registrar_decision(
        self,
        recomendacion: Recomendacion,
        estado: str,
        decision: str,
        **campos,
    ) -> DecisionRecomendacion:
        """
        Cambia el estado de la recomendación y guarda la decisión en una sola
        transacción. decisionrecomendacion.id_recomendacion es UNIQUE: si ya hay
        una decisión (p. ej. ajustar después de aceptar) se actualiza.
        """
        try:
            existente = (
                self.db.query(DecisionRecomendacion)
                .filter(DecisionRecomendacion.id_recomendacion == recomendacion.id_recomendacion)
                .one_or_none()
            )
            d = existente or DecisionRecomendacion(id_recomendacion=recomendacion.id_recomendacion)
            d.decision = decision
            d.fecha_decision = datetime.utcnow()
            for campo, valor in campos.items():
                setattr(d, campo, valor)
            recomendacion.estado = estado
            self.db.add(d)
            self.db.add(recomendacion)
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        self.db.refresh(d)
        return d

    @staticmethod
    def _en_alcance(query, alcance: Alcance):
        if alcance.id_vivienda is not None:
            return query.filter(Recomendacion.id_vivienda == alcance.id_vivienda)
        return query.filter(
            Recomendacion.no_contrato == alcance.no_contrato,
            Recomendacion.cod_comercializadora == alcance.cod_retail,
        )

    def listar_decisiones(self, alcance: Alcance):
        query = self.db.query(DecisionRecomendacion).join(
            Recomendacion, DecisionRecomendacion.id_recomendacion == Recomendacion.id_recomendacion
        )
        return self._en_alcance(query, alcance).order_by(DecisionRecomendacion.fecha_decision.desc()).all()

    def get_ventana(self, recomendacion: Recomendacion) -> VentanaOportunidad | None:
        """Ventana de la que salió la recomendación: hora habitual, días y kWh del uso."""
        return (
            self.db.query(VentanaOportunidad)
            .filter(
                VentanaOportunidad.id_vivienda == recomendacion.id_vivienda,
                VentanaOportunidad.id_electro == recomendacion.id_electro,
                VentanaOportunidad.fecha_calculo == recomendacion.fecha_propuesta,
            )
            .one_or_none()
        )

    def decisiones_del_periodo(self, alcance: Alcance, desde: date | None, hasta: date):
        """[(DecisionRecomendacion, Recomendacion, VentanaOportunidad | None)] con fecha_propuesta en el rango."""
        query = (
            self.db.query(DecisionRecomendacion, Recomendacion, VentanaOportunidad)
            .join(Recomendacion, DecisionRecomendacion.id_recomendacion == Recomendacion.id_recomendacion)
            .outerjoin(
                VentanaOportunidad,
                and_(
                    VentanaOportunidad.id_vivienda == Recomendacion.id_vivienda,
                    VentanaOportunidad.id_electro == Recomendacion.id_electro,
                    VentanaOportunidad.fecha_calculo == Recomendacion.fecha_propuesta,
                ),
            )
            .filter(Recomendacion.fecha_propuesta <= hasta)
        )
        if desde is not None:
            query = query.filter(Recomendacion.fecha_propuesta >= desde)
        return self._en_alcance(query, alcance).order_by(Recomendacion.fecha_propuesta).all()

    def save_plan(self, no_contrato: str, cod_comercializadora: str, fecha: date, plan: list):
        # UNIQUE (contrato, fecha, version): se actualiza si ya existe.
        clave = {
            "no_contrato": no_contrato,
            "cod_comercializadora": cod_comercializadora,
            "fecha_plan": fecha,
            "version": 1,
        }
        entity = self.db.query(PlanHorario).filter_by(**clave).one_or_none() or PlanHorario(**clave)
        entity.plan_json = plan
        return self.save(entity)

    def save_clasificacion(
        self,
        *,
        no_contrato: str,
        cod_comercializadora: str,
        id_electro: int,
        clasificacion: str,
        horas,
        id_cliente: int | None = None,
        id_vivienda: int | None = None,
    ) -> ClasificacionCarga:
        # UNIQUE (no_contrato, cod_comercializadora, id_electro): se actualiza si ya existe.
        entity = (
            self.db.query(ClasificacionCarga)
            .filter(
                ClasificacionCarga.no_contrato == no_contrato,
                ClasificacionCarga.cod_comercializadora == cod_comercializadora,
                ClasificacionCarga.id_electro == id_electro,
            )
            .one_or_none()
        ) or ClasificacionCarga(
            no_contrato=no_contrato,
            cod_comercializadora=cod_comercializadora,
            id_electro=id_electro,
        )
        entity.id_cliente = id_cliente
        entity.id_vivienda = id_vivienda
        entity.clasificacion = clasificacion
        entity.horas_desplazables = horas
        entity.generado_en = datetime.utcnow()
        return self.save(entity)
