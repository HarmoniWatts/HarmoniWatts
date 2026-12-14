from datetime import date

from app.domain.models import (
    VentanaOportunidad,
    PeriodoCritico,
    Recomendacion,
    DecisionRecomendacion,
    ClasificacionCarga,
    PlanHorario,
)


class OptimizationRepo:
    def __init__(self, db, mongo=None):
        self.db = db
        self.mongo = mongo

    def delete_ventanas_del_dia(self, no_contrato: str, cod_comercializadora: str, fecha: date):
        self.db.query(VentanaOportunidad).filter(
            VentanaOportunidad.no_contrato == no_contrato,
            VentanaOportunidad.cod_comercializadora == cod_comercializadora,
            VentanaOportunidad.fecha_calculo == fecha,
        ).delete(synchronize_session=False)
        self.db.commit()

    def save(self, entity):
        self.db.add(entity)
        self.db.commit()
        self.db.refresh(entity)
        return entity

    def listar_ventanas(self, no_contrato: str, cod_comercializadora: str, id_electro=None):
        query = self.db.query(VentanaOportunidad).filter(
            VentanaOportunidad.no_contrato == no_contrato,
            VentanaOportunidad.cod_comercializadora == cod_comercializadora,
        )
        if id_electro is not None:
            query = query.filter(VentanaOportunidad.id_electro == id_electro)
        return query.order_by(VentanaOportunidad.puntuacion.desc()).all()

    def save_decision(self, decision: DecisionRecomendacion):
        return self.save(decision)

    def listar_decisiones(self, no_contrato: str, cod_comercializadora: str):
        return (
            self.db.query(DecisionRecomendacion)
            .join(Recomendacion, DecisionRecomendacion.id_recomendacion == Recomendacion.id_recomendacion)
            .filter(Recomendacion.no_contrato == no_contrato)
            .filter(Recomendacion.cod_comercializadora == cod_comercializadora)
            .order_by(DecisionRecomendacion.fecha_decision.desc())
            .all()
        )

    def save_plan(self, no_contrato: str, fecha: str, plan: list):
        entity = PlanHorario(
            no_contrato=no_contrato,
            cod_comercializadora="",
            fecha_plan=date.fromisoformat(fecha),
            plan_json=plan,
        )
        return self.save(entity)

    def save_clasificacion(self, id_vivienda: int, id_electro: int, clasificacion: str, horas):
        entity = ClasificacionCarga(
            id_vivienda=id_vivienda,
            id_electro=id_electro,
            clasificacion=clasificacion,
            horas_desplazables=horas,
            no_contrato="",
            cod_comercializadora="",
        )
        return self.save(entity)