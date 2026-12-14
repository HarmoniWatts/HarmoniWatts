-- =====================================================
-- MIGRACIÓN: optimization-service (v2)
-- Añade tablas propias del optimizador con la clave de negocio
-- (no_contrato, cod_comercializadora) como identificador principal.
-- Idempotente.
-- =====================================================

BEGIN;

-- =====================================================
-- 0. Helper: resolver id_cliente desde (no_contrato, cod_comercializadora)
-- =====================================================
CREATE OR REPLACE FUNCTION fn_resolver_id_cliente(
    p_no_contrato VARCHAR,
    p_cod_comercializadora VARCHAR
) RETURNS BIGINT LANGUAGE sql STABLE AS $$
    SELECT id_cliente
    FROM cliente
    WHERE no_contrato = p_no_contrato
      AND cod_comercializadora = p_cod_comercializadora
      AND activo = TRUE
    LIMIT 1
$$;

COMMENT ON FUNCTION fn_resolver_id_cliente IS
    'Resuelve id_cliente desde la clave de negocio (no_contrato, cod_comercializadora)';


-- =====================================================
-- 1. VENTANA_OPORTUNIDAD
-- =====================================================
CREATE TABLE IF NOT EXISTS ventana_oportunidad (
    id_ventana              BIGSERIAL PRIMARY KEY,

    -- Clave de negocio (identificadores principales)
    no_contrato             VARCHAR(50) NOT NULL,
    cod_comercializadora    VARCHAR(20) NOT NULL,

    -- Referencias opcionales / derivadas
    id_cliente              BIGINT,                  -- FK lógica a cliente(id_cliente)
    serie_medidor           VARCHAR(50),             -- id del contador en API externa
    id_vivienda             BIGINT,                  -- FK lógica a vivienda(id_vivienda)

    id_electro              BIGINT NOT NULL,
    nombre_electro          VARCHAR(100),
    fecha_calculo           DATE NOT NULL,
    hora_inicio             TIME NOT NULL,
    hora_fin                TIME NOT NULL,
    dias_semana             JSONB NOT NULL DEFAULT '[]'::jsonb,
    costo_uso_actual_cop    DECIMAL(12,2),
    costo_ventana_cop       DECIMAL(12,2),
    ahorro_cop              DECIMAL(12,2),
    ahorro_pct              DECIMAL(6,2),
    kwh_estimado            DECIMAL(10,4),
    impacto_confort         VARCHAR(10) CHECK (impacto_confort IN ('bajo','medio','alto')),
    confort_comprometido    BOOLEAN NOT NULL DEFAULT FALSE,
    motivo_confort          VARCHAR(255),
    puntuacion              DECIMAL(8,4),
    balance_usado           INTEGER,
    es_estimado             BOOLEAN NOT NULL DEFAULT FALSE,
    generado_en             TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT fk_ventana_cliente FOREIGN KEY (id_cliente)
        REFERENCES cliente(id_cliente) ON DELETE SET NULL,
    CONSTRAINT fk_ventana_vivienda FOREIGN KEY (id_vivienda)
        REFERENCES vivienda(id_vivienda) ON DELETE SET NULL,
    CONSTRAINT fk_ventana_electro FOREIGN KEY (id_electro)
        REFERENCES electrodomestico(id_electro) ON DELETE CASCADE,
    CONSTRAINT chk_ventana_horas CHECK (hora_inicio <> hora_fin)
);

CREATE INDEX IF NOT EXISTS idx_ventana_contrato
    ON ventana_oportunidad(no_contrato, cod_comercializadora, fecha_calculo);
CREATE INDEX IF NOT EXISTS idx_ventana_cliente
    ON ventana_oportunidad(id_cliente, fecha_calculo);
CREATE INDEX IF NOT EXISTS idx_ventana_ahorro
    ON ventana_oportunidad(no_contrato, cod_comercializadora, fecha_calculo, ahorro_cop DESC);
CREATE UNIQUE INDEX IF NOT EXISTS uq_ventana_dia_electro_hora
    ON ventana_oportunidad(id_electro, fecha_calculo, hora_inicio, hora_fin);

COMMENT ON TABLE ventana_oportunidad IS
    'Ventanas de oportunidad calculadas por el optimizador (HAR-29). Clave de negocio: (no_contrato, cod_comercializadora)';


-- =====================================================
-- 2. PERIODO_CRITICO
-- =====================================================
CREATE TABLE IF NOT EXISTS periodo_critico (
    id_periodo              BIGSERIAL PRIMARY KEY,

    no_contrato             VARCHAR(50) NOT NULL,
    cod_comercializadora    VARCHAR(20) NOT NULL,
    id_cliente              BIGINT,
    serie_medidor           VARCHAR(50),
    id_vivienda             BIGINT,

    fecha_calculo           DATE NOT NULL,
    hora_inicio             TIME NOT NULL,
    hora_fin                TIME NOT NULL,
    precio_promedio_cop     DECIMAL(12,4),
    precio_max_cop          DECIMAL(12,4),
    umbral_pct_aplicado     DECIMAL(4,2),
    duracion_horas          INTEGER,
    generado_en             TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT fk_periodo_cliente FOREIGN KEY (id_cliente)
        REFERENCES cliente(id_cliente) ON DELETE SET NULL,
    CONSTRAINT fk_periodo_vivienda FOREIGN KEY (id_vivienda)
        REFERENCES vivienda(id_vivienda) ON DELETE SET NULL,
    CONSTRAINT chk_periodo_horas CHECK (hora_inicio <> hora_fin),
    CONSTRAINT chk_periodo_umbral CHECK (umbral_pct_aplicado BETWEEN 0 AND 100)
);

CREATE INDEX IF NOT EXISTS idx_periodo_contrato
    ON periodo_critico(no_contrato, cod_comercializadora, fecha_calculo, hora_inicio);
CREATE UNIQUE INDEX IF NOT EXISTS uq_periodo_contrato_dia_hora
    ON periodo_critico(no_contrato, cod_comercializadora, fecha_calculo, hora_inicio, hora_fin);

COMMENT ON TABLE periodo_critico IS
    'Franjas de alto precio a evitar (HAR-30)';


-- =====================================================
-- 3. CLASIFICACION_CARGA
-- =====================================================
CREATE TABLE IF NOT EXISTS clasificacion_carga (
    id_clasificacion        BIGSERIAL PRIMARY KEY,

    no_contrato             VARCHAR(50) NOT NULL,
    cod_comercializadora    VARCHAR(20) NOT NULL,
    id_cliente              BIGINT,
    serie_medidor           VARCHAR(50),
    id_vivienda             BIGINT,

    id_electro              BIGINT NOT NULL,
    clasificacion           VARCHAR(20) NOT NULL
                              CHECK (clasificacion IN ('optimizable','fijo','desconocida')),
    horas_desplazables      DECIMAL(4,1),
    origen                  VARCHAR(20) NOT NULL DEFAULT 'sistema'
                              CHECK (origen IN ('sistema','usuario')),
    confirmado_en           TIMESTAMPTZ,
    confirmado_por          BIGINT,
    generado_en             TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT fk_clasif_cliente FOREIGN KEY (id_cliente)
        REFERENCES cliente(id_cliente) ON DELETE SET NULL,
    CONSTRAINT fk_clasif_vivienda FOREIGN KEY (id_vivienda)
        REFERENCES vivienda(id_vivienda) ON DELETE SET NULL,
    CONSTRAINT fk_clasif_electro FOREIGN KEY (id_electro)
        REFERENCES electrodomestico(id_electro) ON DELETE CASCADE,
    CONSTRAINT uq_clasif_contrato_electro UNIQUE (no_contrato, cod_comercializadora, id_electro)
);

CREATE INDEX IF NOT EXISTS idx_clasif_contrato
    ON clasificacion_carga(no_contrato, cod_comercializadora);

COMMENT ON TABLE clasificacion_carga IS
    'Clasificación de cargas flexibles (HAR-28)';


-- =====================================================
-- 4. PLAN_HORARIO
-- =====================================================
CREATE TABLE IF NOT EXISTS plan_horario (
    id_plan                 BIGSERIAL PRIMARY KEY,

    no_contrato             VARCHAR(50) NOT NULL,
    cod_comercializadora    VARCHAR(20) NOT NULL,
    id_cliente              BIGINT,
    serie_medidor           VARCHAR(50),
    id_vivienda             BIGINT,

    fecha_plan              DATE NOT NULL,
    version                 INTEGER NOT NULL DEFAULT 1,
    plan_json               JSONB NOT NULL,
    generado_en             TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT fk_plan_cliente FOREIGN KEY (id_cliente)
        REFERENCES cliente(id_cliente) ON DELETE SET NULL,
    CONSTRAINT fk_plan_vivienda FOREIGN KEY (id_vivienda)
        REFERENCES vivienda(id_vivienda) ON DELETE SET NULL,
    CONSTRAINT uq_plan_contrato_fecha_version
        UNIQUE (no_contrato, cod_comercializadora, fecha_plan, version)
);

CREATE INDEX IF NOT EXISTS idx_plan_contrato
    ON plan_horario(no_contrato, cod_comercializadora, fecha_plan DESC);

COMMENT ON TABLE plan_horario IS
    'Plan horario diario (HAR-33). Clave de negocio: (no_contrato, cod_comercializadora)';


-- =====================================================
-- 5. Ajuste a DecisionRecomendacion (columnas nuevas)
-- =====================================================
ALTER TABLE decisionrecomendacion
    ADD COLUMN IF NOT EXISTS valor_ajustado_ahorro DECIMAL(12,2),
    ADD COLUMN IF NOT EXISTS alternativas_descartadas JSONB,
    ADD COLUMN IF NOT EXISTS restricciones_aplicadas JSONB,
    ADD COLUMN IF NOT EXISTS modelo_usado VARCHAR(50),
    ADD COLUMN IF NOT EXISTS motivo_rechazo VARCHAR(255);

COMMENT ON COLUMN decisionrecomendacion.valor_ajustado_ahorro IS
    'Ahorro estimado para la hora ajustada (HAR-36)';


-- =====================================================
-- 6. Vista de oportunidades vigentes
-- =====================================================
CREATE OR REPLACE VIEW v_oportunidades_vigentes AS
SELECT
    vo.id_ventana,
    vo.no_contrato,
    vo.cod_comercializadora,
    vo.id_cliente,
    vo.id_vivienda,
    vo.id_electro,
    vo.nombre_electro,
    vo.fecha_calculo,
    vo.hora_inicio,
    vo.hora_fin,
    vo.ahorro_cop,
    vo.ahorro_pct,
    vo.impacto_confort,
    vo.puntuacion,
    vo.es_estimado
FROM ventana_oportunidad vo
WHERE vo.fecha_calculo = CURRENT_DATE
  AND vo.confort_comprometido = FALSE
ORDER BY vo.no_contrato, vo.cod_comercializadora, vo.ahorro_cop DESC;

COMMENT ON VIEW v_oportunidades_vigentes IS
    'Oportunidades del día sin compromiso de confort';

COMMIT;