#!/bin/sh
# =============================================================================
# CronJob "actualizar-tarifas" (lunes y día 1 de cada mes): para cada comercializadora activa pide a
# tariff-service que descargue y procese los PDFs de tarifas publicados desde el
# primer día del mes anterior hasta hoy. Las tarifas que ya existen no se duplican.
#
# Si después de eso el mes en curso sigue sin tarifas publicadas ni estimadas, pide
# la estimación y la guarda. Cuando se publique la oficial, reemplaza a la estimada.
#
# Extracción y estimación corren en segundo plano en tariff-service; el script
# consulta su estado hasta que terminan para que el Job refleje el resultado.
#
# Corre en postgres:*-alpine (psql + wget de busybox). Variables:
#   PGHOST, PGUSER, PGPASSWORD, PGDATABASE   conexión a PostgreSQL
#   TARIFF_URL                               ej. http://harmoniwatts-tariff-service:8006
#   MAX_ESPERA_SEG (opcional, 1800)          tiempo máximo por extracción o estimación
# =============================================================================
set -eu

MAX_ESPERA_SEG="${MAX_ESPERA_SEG:-1800}"
URL="${TARIFF_URL%/}/api/v1/tariff/extraction"
URL_ESTIMACION="${TARIFF_URL%/}/api/v1/tariff/estimation"

DESDE="$(psql -Atc "SELECT (date_trunc('month', now() AT TIME ZONE 'America/Bogota') - interval '1 month')::date")"
HOY="$(psql -Atc "SELECT (now() AT TIME ZONE 'America/Bogota')::date")"
ANIO="$(psql -Atc "SELECT extract(year FROM now() AT TIME ZONE 'America/Bogota')::int")"
MES="$(psql -Atc "SELECT extract(month FROM now() AT TIME ZONE 'America/Bogota')::int")"
COMERCIALIZADORAS="$(psql -Atc "SELECT cod_comercializadora FROM comercializadora WHERE activo ORDER BY 1")"

if [ -z "$COMERCIALIZADORAS" ]; then
  echo "[actualizar-tarifas] No hay comercializadoras activas."
  exit 0
fi

campo() { # campo <json> <nombre>: valor de texto de un campo del JSON
  echo "$1" | sed -n "s/.*\"$2\":\"\([^\"]*\)\".*/\1/p"
}
numero() { # numero <json> <nombre>
  echo "$1" | sed -n "s/.*\"$2\":\([0-9]*\).*/\1/p"
}

esperar() { # esperar <url>: consulta hasta que termina; deja el resultado en $resp y $estado
  estado=pendiente
  esperado=0
  while [ "$estado" = pendiente ] || [ "$estado" = en_proceso ]; do
    if [ "$esperado" -ge "$MAX_ESPERA_SEG" ]; then
      estado=timeout
      break
    fi
    sleep 15
    esperado=$((esperado + 15))
    resp="$(wget -q -T 30 -O - "$1" 2>&1)" || continue
    estado="$(campo "$resp" estado)"
  done
}
periodos_mes() { # periodos_mes <cod> <condición>: períodos del mes en curso que la cumplen
  psql -v ON_ERROR_STOP=1 -At -v cod="$1" <<SQL
SELECT count(*) FROM periodo_tarifario p JOIN tarifa t USING (id_tarifa)
WHERE t.cod_comercializadora = :'cod' AND p.anio = ${ANIO} AND p.mes = ${MES} AND ($2);
SQL
}
ESTIMADA="p.estado = 'BORRADOR' AND p.observaciones LIKE 'ESTIMADA%'"

estimar_mes() { # estimar_mes <cod>: estima el mes en curso si no hay tarifas publicadas ni estimadas
  existentes="$(periodos_mes "$1" "p.estado = 'PUBLICADA' OR (${ESTIMADA})")" || return 1
  [ "$existentes" -eq 0 ] || return 0

  echo "  $1: sin tarifas de ${ANIO}-${MES}; se pide la estimación"
  body="{\"comercializadora_cod\":\"$1\",\"anio\":${ANIO},\"mes\":${MES},\"persistir\":true}"
  if ! resp="$(wget -q -T 60 -O - --header 'Content-Type: application/json' \
                 --post-data "$body" "${URL_ESTIMACION}/" 2>&1)"; then
    echo "  ERROR $1: no se pudo iniciar la estimación: ${resp}"
    return 1
  fi
  esperar "${URL_ESTIMACION}/$(campo "$resp" id_estimacion)"

  guardadas="$(periodos_mes "$1" "$ESTIMADA")" || return 1
  if [ "$estado" != completado ] || [ "$guardadas" -eq 0 ]; then
    echo "  ERROR $1: estimación en estado ${estado}, ${guardadas} tarifas guardadas"
    return 1
  fi
  echo "  OK    $1: ${guardadas} tarifas estimadas para ${ANIO}-${MES}"
}

fallidos=0
echo "[actualizar-tarifas] PDFs publicados entre ${DESDE} y ${HOY}"
for cod in $COMERCIALIZADORAS; do
  body="{\"comercializadora_cod\":\"${cod}\",\"fecha_inicio\":\"${DESDE}\",\"fecha_fin\":\"${HOY}\"}"
  if ! resp="$(wget -q -T 60 -O - --header 'Content-Type: application/json' \
                 --post-data "$body" "${URL}/manual" 2>&1)"; then
    echo "  ERROR ${cod}: no se pudo iniciar la extracción: ${resp}"
    fallidos=$((fallidos + 1))
    continue
  fi
  id="$(campo "$resp" id_extraccion)"
  echo "  ${cod}: extracción ${id} iniciada"

  esperar "${URL}/estado/${id}"

  case "$estado" in
    completado)
      echo "  OK    ${cod}: $(numero "$resp" tarifas_extraidas) tarifas leídas," \
           "$(numero "$resp" tarifas_insertadas) nuevas"
      ;;
    *)
      echo "  ERROR ${cod}: estado ${estado}: ${resp}"
      fallidos=$((fallidos + 1))
      continue   # sin extracción confiable no se sabe si el mes ya está publicado
      ;;
  esac

  estimar_mes "$cod" || fallidos=$((fallidos + 1))
done

[ "$fallidos" -eq 0 ]
