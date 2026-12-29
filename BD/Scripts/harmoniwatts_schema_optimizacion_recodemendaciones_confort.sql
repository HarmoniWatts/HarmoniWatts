-- =====================================================
-- BASE DE DATOS: HarmoniWatts
-- SISTEMA INTELIGENTE DE GESTIÓN DE DEMANDA ELÉCTRICA
-- =====================================================

-- Crear la base de datos (opcional - ejecutar si no existe)
-- CREATE DATABASE harmoniwatts;
-- \c harmoniwatts;

-- =====================================================
-- HABILITAR EXTENSIONES
-- =====================================================
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- =====================================================
-- TABLA: USUARIO (entidad principal)
-- =====================================================
CREATE TABLE Usuario (
    id_usuario BIGSERIAL PRIMARY KEY,
    nombre VARCHAR(100) NOT NULL,
    email VARCHAR(100) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    telefono VARCHAR(20),
    fecha_registro TIMESTAMP DEFAULT NOW(),
    ultimo_acceso TIMESTAMP,
    activo BOOLEAN DEFAULT TRUE
);

COMMENT ON TABLE Usuario IS 'Persona que utiliza el sistema';
COMMENT ON COLUMN Usuario.id_usuario IS 'Identificador único del usuario';
COMMENT ON COLUMN Usuario.email IS 'Correo electrónico utilizado para login';
COMMENT ON COLUMN Usuario.activo IS 'Estado de la cuenta (true=activa, false=inactiva)';

-- =====================================================
-- TABLA: VIVIENDA
-- =====================================================
CREATE TABLE Vivienda (
    id_vivienda BIGSERIAL PRIMARY KEY,
    id_usuario BIGINT NOT NULL,
    tipo VARCHAR(50) NOT NULL,
    superficie DECIMAL(6,2),
    habitantes INTEGER,
    direccion VARCHAR(200),
    zona_climatica VARCHAR(20),
    fecha_registro TIMESTAMP DEFAULT NOW(),
    CONSTRAINT fk_vivienda_usuario FOREIGN KEY (id_usuario) REFERENCES Usuario(id_usuario) ON DELETE CASCADE
);

COMMENT ON TABLE Vivienda IS 'Hogar del usuario';
COMMENT ON COLUMN Vivienda.tipo IS 'Casa, piso, apartamento, etc.';
COMMENT ON COLUMN Vivienda.zona_climatica IS 'Zona climática según ubicación';

CREATE INDEX idx_vivienda_usuario ON Vivienda(id_usuario);

-- =====================================================
-- TABLA: ELECTRODOMESTICO
-- =====================================================
CREATE TABLE Electrodomestico (
    id_electro BIGSERIAL PRIMARY KEY,
    id_vivienda BIGINT NOT NULL,
    nombre VARCHAR(100) NOT NULL,
    tipo VARCHAR(50) NOT NULL,
    potencia_w INTEGER,
    es_desplazable BOOLEAN DEFAULT FALSE,
    uso_semanal INTEGER,
    horario_habitual TIME,
    activo BOOLEAN DEFAULT TRUE,
    CONSTRAINT fk_electro_vivienda FOREIGN KEY (id_vivienda) REFERENCES Vivienda(id_vivienda) ON DELETE CASCADE
);

COMMENT ON TABLE Electrodomestico IS 'Aparatos eléctricos del hogar';
COMMENT ON COLUMN Electrodomestico.es_desplazable IS 'Indica si el electrodoméstico puede moverse a otra hora';
COMMENT ON COLUMN Electrodomestico.uso_semanal IS 'Veces por semana que se usa (estimado)';
COMMENT ON COLUMN Electrodomestico.horario_habitual IS 'Horario típico de uso';

CREATE INDEX idx_electro_vivienda ON Electrodomestico(id_vivienda);
CREATE INDEX idx_electro_activo ON Electrodomestico(activo);

-- =====================================================
-- TABLA: PREFERENCIACONFORT
-- =====================================================
CREATE TABLE PreferenciaConfort (
    id_preferencia BIGSERIAL PRIMARY KEY,
    id_vivienda BIGINT NOT NULL UNIQUE,
    balance_ahorro_confort INTEGER DEFAULT 50,
    modo_automatizacion BOOLEAN DEFAULT FALSE,
    fecha_actualizacion TIMESTAMP DEFAULT NOW(),
    CONSTRAINT fk_preferencia_vivienda FOREIGN KEY (id_vivienda) REFERENCES Vivienda(id_vivienda) ON DELETE CASCADE,
    CONSTRAINT chk_balance CHECK (balance_ahorro_confort BETWEEN 1 AND 100)
);

COMMENT ON TABLE PreferenciaConfort IS 'Configuración de confort del hogar';
COMMENT ON COLUMN PreferenciaConfort.balance_ahorro_confort IS '1-100: 1=máximo confort, 100=máximo ahorro';
COMMENT ON COLUMN PreferenciaConfort.modo_automatizacion IS 'true=automático, false=solo recomendaciones';

-- =====================================================
-- TABLA: HORARIONOINTERRUPCION
-- =====================================================
CREATE TABLE HorarioNoInterrupcion (
    id_horario BIGSERIAL PRIMARY KEY,
    id_vivienda BIGINT NOT NULL,
    dia_semana INTEGER,
    hora_inicio TIME NOT NULL,
    hora_fin TIME NOT NULL,
    activo BOOLEAN DEFAULT TRUE,
    CONSTRAINT fk_horario_vivienda FOREIGN KEY (id_vivienda) REFERENCES Vivienda(id_vivienda) ON DELETE CASCADE,
    CONSTRAINT chk_dia_semana CHECK (dia_semana BETWEEN 1 AND 7)
);

COMMENT ON TABLE HorarioNoInterrupcion IS 'Bloques horarios restringidos donde no se debe interrumpir';
COMMENT ON COLUMN HorarioNoInterrupcion.dia_semana IS '1=lunes, 7=domingo';

CREATE INDEX idx_horario_vivienda ON HorarioNoInterrupcion(id_vivienda);

-- =====================================================
-- TABLA: TEMPERATURAPREFERIDA
-- =====================================================
CREATE TABLE TemperaturaPreferida (
    id_temp BIGSERIAL PRIMARY KEY,
    id_vivienda BIGINT NOT NULL,
    estacion VARCHAR(20) NOT NULL,
    temp_preferida DECIMAL(3,1),
    temp_max_desvio DECIMAL(3,1),
    activo BOOLEAN DEFAULT TRUE,
    CONSTRAINT fk_temp_vivienda FOREIGN KEY (id_vivienda) REFERENCES Vivienda(id_vivienda) ON DELETE CASCADE
);

COMMENT ON TABLE TemperaturaPreferida IS 'Preferencias de temperatura por estación';
COMMENT ON COLUMN TemperaturaPreferida.estacion IS 'Verano, invierno, primavera, otoño';
COMMENT ON COLUMN TemperaturaPreferida.temp_max_desvio IS 'Máxima desviación aceptable en °C';

CREATE INDEX idx_temp_vivienda ON TemperaturaPreferida(id_vivienda);


-- =====================================================
-- TABLA: RECOMENDACION
-- =====================================================
CREATE TABLE Recomendacion (
    id_recomendacion BIGSERIAL PRIMARY KEY,
    id_vivienda BIGINT NOT NULL,
    id_electro BIGINT NOT NULL,
    fecha_generacion TIMESTAMP DEFAULT NOW(),
    fecha_propuesta DATE NOT NULL,
    hora_inicio_sugerida TIME NOT NULL,
    hora_fin_sugerida TIME NOT NULL,
    ahorro_estimado_eur DECIMAL(6,2),
    impacto_confort INTEGER,
    prioridad INTEGER,
    estado VARCHAR(20) DEFAULT 'pendiente',
    CONSTRAINT fk_recomendacion_vivienda FOREIGN KEY (id_vivienda) REFERENCES Vivienda(id_vivienda) ON DELETE CASCADE,
    CONSTRAINT fk_recomendacion_electro FOREIGN KEY (id_electro) REFERENCES Electrodomestico(id_electro),
    CONSTRAINT chk_impacto_confort CHECK (impacto_confort BETWEEN 1 AND 10),
    CONSTRAINT chk_prioridad CHECK (prioridad BETWEEN 1 AND 5),
    CONSTRAINT chk_estado CHECK (estado IN ('pendiente', 'aplicada', 'descartada'))
);

COMMENT ON TABLE Recomendacion IS 'Sugerencia de optimización para el usuario';
COMMENT ON COLUMN Recomendacion.impacto_confort IS '1-10: 1=mínimo impacto, 10=máximo';
COMMENT ON COLUMN Recomendacion.prioridad IS '1-5: 1=máxima prioridad';
COMMENT ON COLUMN Recomendacion.estado IS 'pendiente, aplicada, descartada';

CREATE INDEX idx_recomendacion_vivienda ON Recomendacion(id_vivienda);
CREATE INDEX idx_recomendacion_electro ON Recomendacion(id_electro);
CREATE INDEX idx_recomendacion_fecha ON Recomendacion(fecha_propuesta);
CREATE INDEX idx_recomendacion_estado ON Recomendacion(estado);

-- =====================================================
-- TABLA: DECISIONRECOMENDACION
-- =====================================================
CREATE TABLE DecisionRecomendacion (
    id_decision BIGSERIAL PRIMARY KEY,
    id_recomendacion BIGINT NOT NULL UNIQUE,
    decision VARCHAR(20) NOT NULL,
    fecha_decision TIMESTAMP DEFAULT NOW(),
    hora_ajustada TIME,
    feedback_usuario TEXT,
    calificacion INTEGER,
    CONSTRAINT fk_decision_recomendacion FOREIGN KEY (id_recomendacion) REFERENCES Recomendacion(id_recomendacion) ON DELETE CASCADE,
    CONSTRAINT chk_decision CHECK (decision IN ('aceptar', 'rechazar', 'ajustar')),
    CONSTRAINT chk_calificacion CHECK (calificacion BETWEEN 1 AND 5)
);

COMMENT ON TABLE DecisionRecomendacion IS 'Acción del usuario sobre una recomendación';
COMMENT ON COLUMN DecisionRecomendacion.decision IS 'aceptar, rechazar, ajustar';
COMMENT ON COLUMN DecisionRecomendacion.hora_ajustada IS 'si se ajustó, nueva hora';
COMMENT ON COLUMN DecisionRecomendacion.calificacion IS '1-5';

CREATE INDEX idx_decision_recomendacion ON DecisionRecomendacion(id_recomendacion);


-- =====================================================
-- FUNCIÓN PARA ACTUALIZAR FECHA DE ACTUALIZACIÓN DE PREFERENCIAS
-- =====================================================
CREATE OR REPLACE FUNCTION actualizar_fecha_preferencias()
RETURNS TRIGGER AS $$
BEGIN
    NEW.fecha_actualizacion = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- =====================================================
-- TRIGGER: Actualizar fecha cuando se modifican preferencias de confort
-- =====================================================
CREATE TRIGGER trigger_actualizar_fecha_preferencias
    BEFORE UPDATE ON PreferenciaConfort
    FOR EACH ROW
    EXECUTE FUNCTION actualizar_fecha_preferencias();



-- =====================================================
-- VISTA: Recomendaciones pendientes por vivienda
-- =====================================================
CREATE OR REPLACE VIEW v_recomendaciones_pendientes AS
SELECT 
    r.id_recomendacion,
    r.id_vivienda,
    e.nombre AS electrodomestico,
    r.fecha_propuesta,
    r.hora_inicio_sugerida,
    r.hora_fin_sugerida,
    r.ahorro_estimado_eur,
    r.impacto_confort,
    r.prioridad,
    v.direccion,
    u.nombre AS usuario
FROM Recomendacion r
INNER JOIN Electrodomestico e ON r.id_electro = e.id_electro
INNER JOIN Vivienda v ON r.id_vivienda = v.id_vivienda
INNER JOIN Usuario u ON v.id_usuario = u.id_usuario
WHERE r.estado = 'pendiente'
  AND r.fecha_propuesta >= CURRENT_DATE
ORDER BY r.prioridad ASC, r.ahorro_estimado_eur DESC;

COMMENT ON VIEW v_recomendaciones_pendientes IS 'Recomendaciones pendientes por vivienda';

-- =====================================================
-- ÍNDICES ADICIONALES PARA RENDIMIENTO
-- =====================================================

-- Índice para recomendaciones por fecha y prioridad
CREATE INDEX idx_recomendacion_fecha_prioridad ON Recomendacion(fecha_propuesta, prioridad) WHERE estado = 'pendiente';


-- =====================================================
-- CONFIGURACIÓN DE ROW LEVEL SECURITY (RLS)
-- =====================================================

-- Habilitar RLS en tablas con datos sensibles
ALTER TABLE Vivienda ENABLE ROW LEVEL SECURITY;
ALTER TABLE Electrodomestico ENABLE ROW LEVEL SECURITY;
ALTER TABLE PreferenciaConfort ENABLE ROW LEVEL SECURITY;
ALTER TABLE HorarioNoInterrupcion ENABLE ROW LEVEL SECURITY;
ALTER TABLE TemperaturaPreferida ENABLE ROW LEVEL SECURITY;

ALTER TABLE Recomendacion ENABLE ROW LEVEL SECURITY;
ALTER TABLE DecisionRecomendacion ENABLE ROW LEVEL SECURITY;


-- =====================================================
-- FIN DEL SCRIPT
-- =====================================================