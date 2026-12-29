-- =============================================================================
-- Migración HAR-4: preferencias de confort
-- =============================================================================
-- Añade horarionointerrupcion.tipo para distinguir:
--   * NO_INTERRUPCION  no se muestran notificaciones ni se proponen usos a esa hora
--   * FUERA_CASA       nadie en la vivienda: no se proponen tareas presenciales
--
-- Ejecutar desde la carpeta HarmoniWatts (PowerShell):
--   Get-Content sql/migrate-preferencias-confort.sql -Raw | docker exec -i keycloak-postgres psql -U keycloak_user -d harmoniwatts -v ON_ERROR_STOP=1
--
-- Idempotente.
-- =============================================================================

BEGIN;

ALTER TABLE horarionointerrupcion
    ADD COLUMN IF NOT EXISTS tipo VARCHAR(20) NOT NULL DEFAULT 'NO_INTERRUPCION';

ALTER TABLE horarionointerrupcion DROP CONSTRAINT IF EXISTS chk_horario_tipo;
ALTER TABLE horarionointerrupcion
    ADD CONSTRAINT chk_horario_tipo CHECK (tipo IN ('NO_INTERRUPCION', 'FUERA_CASA'));

COMMENT ON COLUMN horarionointerrupcion.tipo IS 'NO_INTERRUPCION: sin notificaciones; FUERA_CASA: nadie en la vivienda (HAR-4)';
COMMENT ON COLUMN horarionointerrupcion.hora_fin IS 'Si es menor que hora_inicio cruza la medianoche; 00:00 a 00:00 = todo el día';

COMMIT;
