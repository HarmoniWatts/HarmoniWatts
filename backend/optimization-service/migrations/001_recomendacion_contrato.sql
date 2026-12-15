-- =====================================================
-- optimization-service · 001 · Ajuste a Recomendacion
-- Ejecutar después de BD/Scripts/optimization_service.sql
-- =====================================================
-- El servicio filtra las recomendaciones por (no_contrato, cod_comercializadora)
-- y guarda el ahorro en COP, que no cabe en DECIMAL(6,2).
-- v_recomendaciones_pendientes usa ahorro_estimado_eur: hay que quitarla para
-- cambiar el tipo y volver a crearla igual.
BEGIN;

DROP VIEW IF EXISTS v_recomendaciones_pendientes;

ALTER TABLE recomendacion
    ADD COLUMN IF NOT EXISTS no_contrato VARCHAR(50),
    ADD COLUMN IF NOT EXISTS cod_comercializadora VARCHAR(20),
    ALTER COLUMN ahorro_estimado_eur TYPE DECIMAL(12,2);

CREATE INDEX IF NOT EXISTS idx_recomendacion_contrato
    ON recomendacion(no_contrato, cod_comercializadora);

COMMENT ON COLUMN recomendacion.ahorro_estimado_eur IS
    'Ahorro estimado en COP (el nombre de la columna es heredado)';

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
    v.direccion
FROM Recomendacion r
INNER JOIN Electrodomestico e ON r.id_electro = e.id_electro
INNER JOIN Vivienda v ON r.id_vivienda = v.id_vivienda
WHERE r.estado = 'pendiente'
  AND r.fecha_propuesta >= CURRENT_DATE
ORDER BY r.prioridad ASC, r.ahorro_estimado_eur DESC;

COMMENT ON VIEW v_recomendaciones_pendientes IS 'Recomendaciones pendientes por vivienda';

COMMIT;
