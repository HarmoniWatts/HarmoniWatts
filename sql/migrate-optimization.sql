-- =============================================================================
-- Migración HAR-29: tablas de optimization-service
-- =============================================================================
-- Ventanas de oportunidad del cálculo diario y las tablas que las acompañan
-- (recomendaciones por contrato, plan, clasificación de cargas, períodos críticos).
--
-- Ejecutar desde la carpeta HarmoniWatts (PowerShell):
--   Get-Content sql/migrate-optimization.sql -Raw | docker exec -i keycloak-postgres psql -U keycloak_user -d harmoniwatts -v ON_ERROR_STOP=1
--
-- Idempotente.
-- =============================================================================

BEGIN;

-- 1. VENTANA_OPORTUNIDAD ------------------------------------------------------
-- Una versión previa de desarrollo no tenía posicion ni ahorro_mensual_cop. La tabla es
-- un resultado derivado que se vuelve a calcular a diario, así que se crea de nuevo.
DO $$
BEGIN
  IF to_regclass('ventana_oportunidad') IS NOT NULL
     AND NOT EXISTS (
       SELECT 1 FROM information_schema.columns
       WHERE table_schema = current_schema()
         AND table_name = 'ventana_oportunidad' AND column_name = 'posicion')
  THEN
    DROP VIEW IF EXISTS v_oportunidades_vigentes;
    DROP TABLE ventana_oportunidad;
  END IF;
END $$;

CREATE TABLE IF NOT EXISTS ventana_oportunidad (
    id_ventana              BIGSERIAL PRIMARY KEY,
    id_vivienda             BIGINT NOT NULL REFERENCES vivienda(id_vivienda) ON DELETE CASCADE,
    no_contrato             VARCHAR(50),
    cod_comercializadora    VARCHAR(20),
    id_electro              BIGINT NOT NULL REFERENCES electrodomestico(id_electro) ON DELETE CASCADE,
    nombre_electro          VARCHAR(100),
    fecha_calculo           DATE NOT NULL,
    posicion                INTEGER NOT NULL,
    hora_actual             TIME NOT NULL,
    hora_inicio             TIME NOT NULL,
    hora_fin                TIME NOT NULL,
    dias_semana             JSONB NOT NULL DEFAULT '[]'::jsonb,
    kwh_estimado            DECIMAL(10,4),
    costo_uso_actual_cop    DECIMAL(12,2),
    costo_ventana_cop       DECIMAL(12,2),
    ahorro_cop              DECIMAL(12,2),
    ahorro_mensual_cop      DECIMAL(12,2),
    ahorro_pct              DECIMAL(6,2),
    generado_en             TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_ventana_electro_dia UNIQUE (id_electro, fecha_calculo)
);

-- HAR-40: puntuación según el balance ahorro/confort de la vivienda
ALTER TABLE ventana_oportunidad ADD COLUMN IF NOT EXISTS puntuacion DECIMAL(6,4);
ALTER TABLE ventana_oportunidad ADD COLUMN IF NOT EXISTS balance_usado INTEGER;

CREATE INDEX IF NOT EXISTS idx_ventana_vivienda
    ON ventana_oportunidad(id_vivienda, fecha_calculo, posicion);
CREATE INDEX IF NOT EXISTS idx_ventana_contrato
    ON ventana_oportunidad(no_contrato, cod_comercializadora, fecha_calculo);

COMMENT ON TABLE ventana_oportunidad IS
    'Mejor hora de cada electrodoméstico según el cálculo del día (HAR-29)';
COMMENT ON COLUMN ventana_oportunidad.posicion IS
    'Puesto en el ranking de la vivienda: 1 = mayor puntuación';
COMMENT ON COLUMN ventana_oportunidad.puntuacion IS
    '0-1: combina ahorro mensual y desplazamiento de la hora según balance_usado (HAR-40)';
COMMENT ON COLUMN ventana_oportunidad.balance_usado IS
    'preferenciaconfort.balance_ahorro_confort usado: 1 = máximo confort, 100 = máximo ahorro';
COMMENT ON COLUMN ventana_oportunidad.dias_semana IS '1 = lunes … 7 = domingo';

-- 2. PERIODO_CRITICO ----------------------------------------------------------
CREATE TABLE IF NOT EXISTS periodo_critico (
    id_periodo              BIGSERIAL PRIMARY KEY,
    no_contrato             VARCHAR(50) NOT NULL,
    cod_comercializadora    VARCHAR(20) NOT NULL,
    id_cliente              BIGINT REFERENCES cliente(id_cliente) ON DELETE SET NULL,
    serie_medidor           VARCHAR(50),
    id_vivienda             BIGINT REFERENCES vivienda(id_vivienda) ON DELETE SET NULL,
    fecha_calculo           DATE NOT NULL,
    hora_inicio             TIME NOT NULL,
    hora_fin                TIME NOT NULL,
    precio_promedio_cop     DECIMAL(12,4),
    precio_max_cop          DECIMAL(12,4),
    umbral_pct_aplicado     DECIMAL(4,2),
    duracion_horas          INTEGER,
    generado_en             TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_periodo_horas CHECK (hora_inicio <> hora_fin),
    CONSTRAINT chk_periodo_umbral CHECK (umbral_pct_aplicado BETWEEN 0 AND 100)
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_periodo_contrato_dia_hora
    ON periodo_critico(no_contrato, cod_comercializadora, fecha_calculo, hora_inicio, hora_fin);

COMMENT ON TABLE periodo_critico IS 'Franjas de alto precio a evitar (HAR-30)';

-- 3. CLASIFICACION_CARGA ------------------------------------------------------
CREATE TABLE IF NOT EXISTS clasificacion_carga (
    id_clasificacion        BIGSERIAL PRIMARY KEY,
    no_contrato             VARCHAR(50) NOT NULL,
    cod_comercializadora    VARCHAR(20) NOT NULL,
    id_cliente              BIGINT REFERENCES cliente(id_cliente) ON DELETE SET NULL,
    serie_medidor           VARCHAR(50),
    id_vivienda             BIGINT REFERENCES vivienda(id_vivienda) ON DELETE SET NULL,
    id_electro              BIGINT NOT NULL REFERENCES electrodomestico(id_electro) ON DELETE CASCADE,
    clasificacion           VARCHAR(20) NOT NULL
                              CHECK (clasificacion IN ('optimizable','fijo','desconocida')),
    horas_desplazables      DECIMAL(4,1),
    origen                  VARCHAR(20) NOT NULL DEFAULT 'sistema'
                              CHECK (origen IN ('sistema','usuario')),
    confirmado_en           TIMESTAMPTZ,
    confirmado_por          BIGINT,
    generado_en             TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_clasif_contrato_electro UNIQUE (no_contrato, cod_comercializadora, id_electro)
);

COMMENT ON TABLE clasificacion_carga IS 'Clasificación de cargas flexibles (HAR-28)';

-- 4. PLAN_HORARIO -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS plan_horario (
    id_plan                 BIGSERIAL PRIMARY KEY,
    no_contrato             VARCHAR(50) NOT NULL,
    cod_comercializadora    VARCHAR(20) NOT NULL,
    id_cliente              BIGINT REFERENCES cliente(id_cliente) ON DELETE SET NULL,
    serie_medidor           VARCHAR(50),
    id_vivienda             BIGINT REFERENCES vivienda(id_vivienda) ON DELETE SET NULL,
    fecha_plan              DATE NOT NULL,
    version                 INTEGER NOT NULL DEFAULT 1,
    plan_json               JSONB NOT NULL,
    generado_en             TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_plan_contrato_fecha_version
        UNIQUE (no_contrato, cod_comercializadora, fecha_plan, version)
);

COMMENT ON TABLE plan_horario IS 'Plan horario diario (HAR-33)';

-- 5. DECISIONRECOMENDACION ----------------------------------------------------
ALTER TABLE decisionrecomendacion
    ADD COLUMN IF NOT EXISTS valor_ajustado_ahorro DECIMAL(12,2),
    ADD COLUMN IF NOT EXISTS alternativas_descartadas JSONB,
    ADD COLUMN IF NOT EXISTS restricciones_aplicadas JSONB,
    ADD COLUMN IF NOT EXISTS modelo_usado VARCHAR(50),
    ADD COLUMN IF NOT EXISTS motivo_rechazo VARCHAR(255);

-- 6. RECOMENDACION ------------------------------------------------------------
-- El ahorro se guarda en COP, que no cabe en DECIMAL(6,2). v_recomendaciones_pendientes usa
-- la columna: hay que quitarla para cambiar el tipo y volver a crearla igual.
DROP VIEW IF EXISTS v_recomendaciones_pendientes;

ALTER TABLE recomendacion
    ADD COLUMN IF NOT EXISTS no_contrato VARCHAR(50),
    ADD COLUMN IF NOT EXISTS cod_comercializadora VARCHAR(20),
    ALTER COLUMN ahorro_estimado_eur TYPE DECIMAL(12,2);

CREATE INDEX IF NOT EXISTS idx_recomendacion_contrato
    ON recomendacion(no_contrato, cod_comercializadora);

COMMENT ON COLUMN recomendacion.ahorro_estimado_eur IS
    'Ahorro estimado por uso en COP (el nombre de la columna es heredado)';

CREATE VIEW v_recomendaciones_pendientes AS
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
    v.direccion
FROM recomendacion r
INNER JOIN electrodomestico e ON r.id_electro = e.id_electro
INNER JOIN vivienda v ON r.id_vivienda = v.id_vivienda
WHERE r.estado = 'pendiente'
  AND r.fecha_propuesta >= CURRENT_DATE
ORDER BY r.prioridad ASC, r.ahorro_estimado_eur DESC;

COMMENT ON VIEW v_recomendaciones_pendientes IS 'Recomendaciones pendientes por vivienda';

COMMIT;
