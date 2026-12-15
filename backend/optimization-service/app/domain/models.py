from sqlalchemy import (
    Column, BigInteger, Integer, String, Numeric, Boolean,
    DateTime, Time, Date, JSON, Text, ForeignKey
)
from sqlalchemy.orm import declarative_base
from datetime import datetime

Base = declarative_base()

# ------------------------------------------------------------------
# Tablas existentes (solo lo que usamos)
# ------------------------------------------------------------------
class Cliente(Base):
    __tablename__ = "cliente"
    id_cliente = Column(BigInteger, primary_key=True)
    no_contrato = Column(String(50), nullable=False)
    cod_comercializadora = Column(String(20), nullable=False)
    # ... resto de columnas

class Vivienda(Base):
    __tablename__ = "vivienda"
    id_vivienda = Column(BigInteger, primary_key=True)

class Electrodomestico(Base):
    __tablename__ = "electrodomestico"
    id_electro = Column(BigInteger, primary_key=True)
    id_vivienda = Column(BigInteger, ForeignKey("vivienda.id_vivienda"))
    nombre = Column(String(100))
    tipo = Column(String(50))
    potencia_w = Column(Integer)
    es_desplazable = Column(Boolean, default=False)
    uso_semanal = Column(Integer)
    horario_habitual = Column(Time)
    activo = Column(Boolean, default=True)

class PreferenciaConfort(Base):
    __tablename__ = "preferenciaconfort"
    id_preferencia = Column(BigInteger, primary_key=True)
    id_vivienda = Column(BigInteger, ForeignKey("vivienda.id_vivienda"), unique=True)
    balance_ahorro_confort = Column(Integer, default=50)
    modo_automatizacion = Column(Boolean, default=False)
    fecha_actualizacion = Column(DateTime, default=datetime.utcnow)

class Recomendacion(Base):
    __tablename__ = "recomendacion"
    id_recomendacion = Column(BigInteger, primary_key=True)
    no_contrato = Column(String(50), nullable=True, index=True)
    cod_comercializadora = Column(String(20), nullable=True, index=True)
    id_vivienda = Column(BigInteger, ForeignKey("vivienda.id_vivienda"), nullable=False)
    id_electro = Column(BigInteger, ForeignKey("electrodomestico.id_electro"), nullable=False)
    fecha_generacion = Column(DateTime, default=datetime.utcnow)
    fecha_propuesta = Column(Date, nullable=False)
    hora_inicio_sugerida = Column(Time, nullable=False)
    hora_fin_sugerida = Column(Time, nullable=False)
    # Guarda COP: requiere DECIMAL(12,2) (ver BD/Scripts/optimization_service.sql, sección 7)
    ahorro_estimado_eur = Column(Numeric(12, 2))
    impacto_confort = Column(Integer)
    prioridad = Column(Integer)
    # CHECK en BD: 'pendiente', 'aplicada', 'descartada'
    estado = Column(String(20), default="pendiente")

class DecisionRecomendacion(Base):
    __tablename__ = "decisionrecomendacion"
    id_decision = Column(BigInteger, primary_key=True)
    id_recomendacion = Column(
        BigInteger, ForeignKey("recomendacion.id_recomendacion"),
        unique=True, nullable=False
    )
    decision = Column(String(20), nullable=False)
    fecha_decision = Column(DateTime, default=datetime.utcnow)
    hora_ajustada = Column(Time, nullable=True)
    feedback_usuario = Column(Text, nullable=True)
    calificacion = Column(Integer, nullable=True)
    valor_ajustado_ahorro = Column(Numeric(12, 2), nullable=True)
    alternativas_descartadas = Column(JSON, nullable=True)
    restricciones_aplicadas = Column(JSON, nullable=True)
    modelo_usado = Column(String(50), nullable=True)
    motivo_rechazo = Column(String(255), nullable=True)

# ------------------------------------------------------------------
# Tablas nuevas (con clave de negocio)
# ------------------------------------------------------------------
class VentanaOportunidad(Base):
    __tablename__ = "ventana_oportunidad"
    id_ventana = Column(BigInteger, primary_key=True)

    no_contrato = Column(String(50), nullable=False, index=True)
    cod_comercializadora = Column(String(20), nullable=False, index=True)
    id_cliente = Column(BigInteger, ForeignKey("cliente.id_cliente"), nullable=True)
    serie_medidor = Column(String(50), nullable=True)
    id_vivienda = Column(BigInteger, ForeignKey("vivienda.id_vivienda"), nullable=True)

    id_electro = Column(BigInteger, ForeignKey("electrodomestico.id_electro"), nullable=False)
    nombre_electro = Column(String(100))
    fecha_calculo = Column(Date, nullable=False)
    hora_inicio = Column(Time, nullable=False)
    hora_fin = Column(Time, nullable=False)
    dias_semana = Column(JSON, default=list)
    costo_uso_actual_cop = Column(Numeric(12, 2))
    costo_ventana_cop = Column(Numeric(12, 2))
    ahorro_cop = Column(Numeric(12, 2))
    ahorro_pct = Column(Numeric(6, 2))
    kwh_estimado = Column(Numeric(10, 4))
    impacto_confort = Column(String(10))
    confort_comprometido = Column(Boolean, default=False)
    motivo_confort = Column(String(255))
    puntuacion = Column(Numeric(8, 4))
    balance_usado = Column(Integer)
    es_estimado = Column(Boolean, default=False)
    generado_en = Column(DateTime, default=datetime.utcnow)

class PeriodoCritico(Base):
    __tablename__ = "periodo_critico"
    id_periodo = Column(BigInteger, primary_key=True)

    no_contrato = Column(String(50), nullable=False)
    cod_comercializadora = Column(String(20), nullable=False)
    id_cliente = Column(BigInteger, ForeignKey("cliente.id_cliente"), nullable=True)
    serie_medidor = Column(String(50), nullable=True)
    id_vivienda = Column(BigInteger, ForeignKey("vivienda.id_vivienda"), nullable=True)

    fecha_calculo = Column(Date, nullable=False)
    hora_inicio = Column(Time, nullable=False)
    hora_fin = Column(Time, nullable=False)
    precio_promedio_cop = Column(Numeric(12, 4))
    precio_max_cop = Column(Numeric(12, 4))
    umbral_pct_aplicado = Column(Numeric(4, 2))
    duracion_horas = Column(Integer)
    generado_en = Column(DateTime, default=datetime.utcnow)

class ClasificacionCarga(Base):
    __tablename__ = "clasificacion_carga"
    id_clasificacion = Column(BigInteger, primary_key=True)

    no_contrato = Column(String(50), nullable=False)
    cod_comercializadora = Column(String(20), nullable=False)
    id_cliente = Column(BigInteger, ForeignKey("cliente.id_cliente"), nullable=True)
    serie_medidor = Column(String(50), nullable=True)
    id_vivienda = Column(BigInteger, ForeignKey("vivienda.id_vivienda"), nullable=True)

    id_electro = Column(BigInteger, ForeignKey("electrodomestico.id_electro"), nullable=False)
    clasificacion = Column(String(20), nullable=False)
    horas_desplazables = Column(Numeric(4, 1))
    origen = Column(String(20), default="sistema")
    confirmado_en = Column(DateTime, nullable=True)
    confirmado_por = Column(BigInteger, nullable=True)
    generado_en = Column(DateTime, default=datetime.utcnow)

class PlanHorario(Base):
    __tablename__ = "plan_horario"
    id_plan = Column(BigInteger, primary_key=True)

    no_contrato = Column(String(50), nullable=False)
    cod_comercializadora = Column(String(20), nullable=False)
    id_cliente = Column(BigInteger, ForeignKey("cliente.id_cliente"), nullable=True)
    serie_medidor = Column(String(50), nullable=True)
    id_vivienda = Column(BigInteger, ForeignKey("vivienda.id_vivienda"), nullable=True)

    fecha_plan = Column(Date, nullable=False)
    version = Column(Integer, default=1)
    plan_json = Column(JSON, nullable=False)
    generado_en = Column(DateTime, default=datetime.utcnow)