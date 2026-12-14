from datetime import datetime, time

from app.domain.models import Recomendacion, DecisionRecomendacion


class DecisionesService:
    def __init__(self, pg_repo, mongo_repo, events):
        self.pg_repo = pg_repo
        self.mongo_repo = mongo_repo
        self.events = events

    async def registrar(self, no_contrato, cod_retail, id_recomendacion, decision,
                        usuario, sesion, **kwargs):
        # 1) PostgreSQL: registro canónico
        d = DecisionRecomendacion(
            id_recomendacion=id_recomendacion,
            decision=decision,
            hora_ajustada=kwargs.get("hora_ajustada"),
            feedback_usuario=kwargs.get("feedback_usuario"),
            calificacion=kwargs.get("calificacion"),
            valor_ajustado_ahorro=kwargs.get("valor_ajustado_ahorro"),
            motivo_rechazo=kwargs.get("motivo_rechazo"),
            alternativas_descartadas=kwargs.get("alternativas_descartadas"),
            restricciones_aplicadas=kwargs.get("restricciones_aplicadas"),
            modelo_usado=kwargs.get("modelo_usado"),
        )
        self.pg_repo.save_decision(d)

        # 2) MongoDB: detalle extendido
        await self.mongo_repo.log_decision_detalle({
            "no_contrato": no_contrato,
            "cod_comercializadora": cod_retail,
            "id_decision": d.id_decision,
            "id_recomendacion": id_recomendacion,
            "decision": decision,
            "hora_ajustada": kwargs.get("hora_ajustada"),
            "valor_ajustado_ahorro": kwargs.get("valor_ajustado_ahorro"),
            "motivo_rechazo": kwargs.get("motivo_rechazo"),
            "alternativas_descartadas": kwargs.get("alternativas_descartadas"),
            "restricciones_aplicadas": kwargs.get("restricciones_aplicadas"),
            "modelo_usado": kwargs.get("modelo_usado"),
            "usuario": usuario,
            "sesion": sesion,
            "creado_en": datetime.utcnow(),
        })

        # 3) Evento
        await self.events.publish(
            f"recomendacion.{'aceptada' if decision == 'aceptar' else 'rechazada'}",
            {"no_contrato": no_contrato, "cod_retail": cod_retail, "id_recomendacion": id_recomendacion},
        )
        return d

    async def aceptar(self, no_contrato, cod_retail, id_recomendacion, token):
        return await self._cambiar_estado(no_contrato, cod_retail, id_recomendacion, "aceptada", "aceptar")

    async def rechazar(self, no_contrato, cod_retail, id_recomendacion, motivo, token):
        return await self._cambiar_estado(
            no_contrato,
            cod_retail,
            id_recomendacion,
            "rechazada",
            "rechazar",
            motivo_rechazo=motivo,
        )

    async def ajustar(self, no_contrato, cod_retail, id_recomendacion, hora, token):
        return await self._cambiar_estado(
            no_contrato,
            cod_retail,
            id_recomendacion,
            "ajustada",
            "ajustar",
            hora_ajustada=time.fromisoformat(hora),
        )

    async def aceptar_lote(self, no_contrato, cod_retail, ids, token):
        results = []
        for id_recomendacion in ids:
            try:
                decision = await self.aceptar(no_contrato, cod_retail, id_recomendacion, token)
                results.append({"id_recomendacion": id_recomendacion, "success": True, "id_decision": decision.id_decision})
            except Exception as exc:
                results.append({"id_recomendacion": id_recomendacion, "success": False, "error": str(exc)})
        return results

    async def listar(self, no_contrato, cod_retail, token):
        decisiones = self.pg_repo.listar_decisiones(no_contrato, cod_retail)
        return [
            {
                "id_decision": d.id_decision,
                "id_recomendacion": d.id_recomendacion,
                "decision": d.decision,
                "fecha_decision": d.fecha_decision.isoformat() if d.fecha_decision else None,
                "hora_ajustada": d.hora_ajustada.strftime("%H:%M") if d.hora_ajustada else None,
                "feedback_usuario": d.feedback_usuario,
                "calificacion": d.calificacion,
                "motivo_rechazo": d.motivo_rechazo,
            }
            for d in decisiones
        ]

    async def _cambiar_estado(
        self,
        no_contrato,
        cod_retail,
        id_recomendacion,
        estado,
        accion,
        **kwargs,
    ):
        recomendacion = self.pg_repo.db.get(Recomendacion, id_recomendacion)
        if recomendacion is None:
            raise ValueError("Recomendacion no encontrada")
        if recomendacion.no_contrato != no_contrato or recomendacion.cod_comercializadora != cod_retail:
            raise ValueError("Recomendacion no pertenece al contrato")

        recomendacion.estado = estado
        self.pg_repo.save(recomendacion)
        return await self.registrar(
            no_contrato,
            cod_retail,
            id_recomendacion,
            accion,
            usuario=None,
            sesion=None,
            **kwargs,
        )