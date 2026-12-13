# Contrato REST: Caracterización de perfiles (`/clusters`)

Este documento describe la API del `prediction-service` que expone la caracterización de perfiles de consumo, es decir, los clústeres de medidores y su perfil de negocio. Refleja el **estado actual del código** en la rama `feature/HAR-109-caracterizacion-prediction-service`. Sirve a la HU *Caracterización automática de perfil* y a la subtarea HAR-109.

- Router: [app/api/routes/cluster.py](../app/api/routes/cluster.py)
- Servicio: [app/services/cluster_service.py](../app/services/cluster_service.py)
- Esquemas: [app/models/schemas/cluster_schemas.py](../app/models/schemas/cluster_schemas.py)
- Lógica de métricas y perfiles: [app/services/cluster_metrics.py](../app/services/cluster_metrics.py) y [app/services/cluster_characterization.py](../app/services/cluster_characterization.py)

---

## 1. Convenciones

| Aspecto | Valor actual |
|---|---|
| Base URL | `http://<host>:<port>/api/v1/clusters` |
| Formato | JSON (`application/json`) |
| Autenticación | Ninguna en el servicio. CORS abierto (`*`). |
| Unidades | Energía en kWh. `media_kwh` y `max_kwh` están en kWh/h (promedio horario). `consumo_mensual*` está en kWh/mes. |
| Horas | De 0 a 23 (hora local de la serie). |
| Franja día / noche | Día: 08–18 h. Noche: 22–06 h. |
| Días hábiles / fin de semana | Hábiles: lunes a viernes (`dayofweek` 0–4). Fin de semana: sábado y domingo (5–6). |
| Errores | Formato FastAPI: `{ "detail": "<mensaje>" }` |

### Códigos de error

| HTTP | Causa |
|---|---|
| `404` | El medidor no está en `meta.json → labels` (`KeyError`), o no tiene historia suficiente (`InsufficientHistoryError`, menos de 168 h). |
| `422` | Falló la validación del cuerpo o de la ruta (Pydantic), o un parámetro no es aplicable (`ParametroInvalidoError`: fechas inválidas, filtros no soportados). |
| `502` | El `consumption-service` no devolvió historia válida para ningún medidor (`ConsumptionServiceError`, solo en `PUT /characterize`). |
| `503` | Falta un archivo en `app/model/artifacts/` (`ModelNotLoadedError`). |
| `500` | Error no controlado: el servicio responde `"Error interno del servicio"`. |

---

## 2. Modelo de caracterización

1. **Variable de agrupamiento:** el perfil semanal de 168 valores (`dayofweek*24 + hora`), con el consumo medio de cada hora, normalizado con z-score por medidor (`feature: "perfil_semanal_zscore_168"`).
2. **Agrupamiento:** K-means con distancia DTW (`meta.json`: `cluster_method: "dtw"`, `k: 4`). El modelo es `cluster_model.joblib`. La asignación de cada medidor está en `meta.json → labels`.
3. **Métricas por perfil** (`metricas_perfil`):

   | Métrica | Definición |
   |---|---|
   | `coc_dia_noche` | Consumo medio de día (08–18 h) dividido por el consumo medio de noche (22–06 h). |
   | `coc_habil_finde` | Consumo medio de días hábiles dividido por el del fin de semana. |
   | `hora_pico` | `argmax` del perfil diario promedio de los 7 días. |
   | `factor_carga` | Media dividida por el máximo del perfil. |
   | `media_kwh`, `max_kwh` | Media y máximo del perfil, en kWh/h. |

4. **Nivel de consumo:** terciles del consumo mensual (`terciles.json`): bajo si es ≤ q33, medio si es ≤ q66 y alto en otro caso.
5. **Perfil de negocio** (`clasificar_perfil_negocio`). Las reglas se evalúan en este orden:

   | Orden | ID | Perfil | Condición |
   |---|---|---|---|
   | 1 | 4 | Consumo Plano / Carga Base Alta | `factor_carga ≥ 0.75` |
   | 2 | 3 | Consumo Nocturno / Industrial | `hora_pico ≥ 21` o `hora_pico ≤ 5` |
   | 3 | 1 | Trabajador Diurno (Doble Pico) | `hora_pico` en 6–8 o 18–22 y `coc_dia_noche < 0.8` |
   | 4 | 2 | Hogar Permanente / Oficina Diurna | `9 ≤ hora_pico ≤ 18` y `coc_dia_noche ≥ 0.8` |
   | 5 | 2 o 1 | (respaldo) | Perfil 2 si `coc_dia_noche ≥ 1.2`; si no, perfil 1. |

6. **Desvío (drift):** la distancia euclídea entre el z-score del medidor y el centroide de su clúster, comparada con `drift_threshold_p95`, el percentil 95 de las distancias de los miembros del clúster.

### Estado actual de los archivos (`app/model/artifacts/`)

| Clúster | Miembros | Hora pico | Día/noche | Factor de carga | Nivel | Perfil |
|---|---|---|---|---|---|---|
| 0 | 172 | 20 | 1.30 | 0.61 | Medio | 2 · Hogar Permanente/Oficina |
| 1 | 176 | 23 | 1.03 | 0.54 | Medio | 3 · Consumo Nocturno / Industrial |
| 2 | 212 | 2 | 0.76 | 0.63 | Alto | 3 · Consumo Nocturno / Industrial |
| 3 | 78 | 11 | 2.58 | 0.29 | Alto | 2 · Hogar Permanente/Oficina |

Hay 638 medidores válidos y 0 descartados. La tabla refleja los archivos actuales, generados fuera del servicio; cambia tras el primer `PUT /clusters/characterize`. Los terciles del consumo mensual son q33 = 86.49 y q66 = 164.82 kWh/mes.

---

## 3. Endpoints

| Método | Ruta | Propósito |
|---|---|---|
| GET | `/clusters/metrics` | Caracterización de todos los clústeres. |
| GET | `/clusters/metrics/{no_contrato}/{cod_retail}` | Perfil y métricas del medidor de un contrato. |
| PUT | `/clusters/characterize` | Recalcula la caracterización con el histórico actual y, si se pide, guarda los archivos. |
| GET | `/clusters/centroids` | Centroides y umbrales de desvío. |
| GET | `/clusters/resumen` | Resumen de la última caracterización. |
| GET | `/clusters/terciles` | Cortes de los terciles de consumo. |
| GET | `/clusters/descartados` | Medidores excluidos de la caracterización. |

### 3.1. `GET /clusters/metrics`

Lee `cluster_metrics.parquet` y `resumen.json`. **No recalcula nada.**

**Respuesta `200`** (`ClusterCharacterizationResponse`):

```json
{
  "n_clusters": 4,
  "n_clusters_con_metricas": 4,
  "escrita": false,
  "ruta_parquet": "cluster_metrics.parquet",
  "ruta_centroides": "cluster_centroids.json",
  "clusters": [
    {
      "cluster_id": 0,
      "n_miembros": 172,
      "coc_dia_noche": 1.3022,
      "coc_habil_finde": 0.8427,
      "hora_pico": 20,
      "factor_carga": 0.6107,
      "media_kwh": 0.2169,
      "max_kwh": 0.3551,
      "consumo_mensual": 159.27,
      "nivel_consumo": "medio",
      "perfil_id": 2,
      "perfil_nombre": "Hogar Permanente/Oficina",
      "recomendacion": "Consumo diurno sostenido: concentrar cargas flexibles en las horas más baratas, revisar equipos de uso continuo y evaluar autogeneración solar.",
      "coc_dia_noche_p50_miembros": 1.2030,
      "coc_dia_noche_iqr_miembros": 0.3365,
      "coc_habil_finde_p50_miembros": 0.9635,
      "coc_habil_finde_iqr_miembros": 0.1260,
      "factor_carga_p50_miembros": 0.5598,
      "factor_carga_iqr_miembros": 0.1690,
      "media_kwh_p50_miembros": 0.1440,
      "media_kwh_iqr_miembros": 0.1593,
      "hora_pico_moda_miembros": 20
    }
  ]
}
```

**Campos de `ClusterMetricsItem`**

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `cluster_id` | int | sí | Identificador del clúster. |
| `n_miembros` | int | sí | Medidores asignados. |
| `coc_dia_noche`, `coc_habil_finde` | float | sí | Cocientes del centroide en kWh. |
| `hora_pico` | int (0–23) | sí | Hora pico del centroide. |
| `factor_carga`, `media_kwh`, `max_kwh` | float | sí | Métricas del centroide. |
| `consumo_mensual` | float o null | no | kWh/mes medio de los miembros del clúster. |
| `nivel_consumo` | string o null | no | `bajo`, `medio` o `alto` (siempre en minúscula). |
| `perfil_id`, `perfil_nombre`, `recomendacion` | int, string, string o null | no | Perfil de negocio. |
| `*_p50_miembros`, `*_iqr_miembros` | float o null | no | Mediana y rango intercuartílico de los miembros. |
| `hora_pico_moda_miembros` | int o null | no | Moda de la hora pico de los miembros. |

> Al leer el parquet, el servicio normaliza los nombres: si el archivo trae `consumo_mensual_medio_kwh` (parquets generados fuera del servicio), lo expone como `consumo_mensual`, y pasa `nivel_consumo` a minúscula. Las columnas que no están en el esquema (`regla_aplicada`, `drift_threshold_p95`, `corr_vs_empirico`, etc.) no se devuelven aquí; sí aparecen en `metricas_cluster` de §3.2.

**Errores:** `503` si falta el parquet o `resumen.json`.

---

### 3.2. `GET /clusters/metrics/{no_contrato}/{cod_retail}`

Busca el medidor del contrato en el `consumption-service`: pide 604 h de lecturas horarias y exige al menos 168. Después devuelve el clúster del medidor, sus métricas, el perfil de negocio y si hay desvío. **Este es el endpoint con el que el usuario ve su perfil** (CA4).

| Parámetro de ruta | Tipo | Descripción |
|---|---|---|
| `no_contrato` | string | Número de contrato. |
| `cod_retail` | string | Código del comercializador. |

**Respuesta `200`** (`MeterClusterMetricsResponse`):

```json
{
  "meter_no": "MNF2C78E56FF",
  "cluster_id": 0,
  "metricas_medidor": {
    "coc_dia_noche": 1.18,
    "coc_habil_finde": 0.97,
    "hora_pico": 20,
    "factor_carga": 0.55,
    "media_kwh": 0.14,
    "max_kwh": 0.26,
    "consumo_mensual": 103.4
  },
  "metricas_cluster": { "cluster_id": 0, "n_miembros": 172, "...": "fila completa del parquet" },
  "perfil_negocio": {
    "perfil_id": 2,
    "perfil_nombre": "Hogar Permanente/Oficina",
    "recomendacion": "Consumo diurno sostenido: concentrar cargas flexibles en las horas más baratas, revisar equipos de uso continuo y evaluar autogeneración solar.",
    "nivel_consumo": "medio"
  },
  "distancia_centroide": 9.87,
  "drift": false
}
```

Los valores de `metricas_medidor` y `distancia_centroide` son ilustrativos.

| Campo | Tipo | Descripción |
|---|---|---|
| `meter_no` | string | Medidor del contrato. |
| `cluster_id` | int | Clúster asignado según `meta.json → labels`. |
| `metricas_medidor` | object | Métricas del perfil de 168 h del medidor (§2.3). `consumo_mensual` = kWh/h medio de las lecturas × 24 × 30.4. |
| `metricas_cluster` | object | Fila completa del parquet, con todas sus columnas (NaN → `null`). |
| `perfil_negocio` | object | `perfil_id`, `perfil_nombre`, `recomendacion` y `nivel_consumo` del clúster. |
| `distancia_centroide` | float o null | Distancia entre el z-score del medidor y el centroide. Es `null` si el perfil está incompleto. |
| `drift` | bool | `true` si `distancia_centroide > drift_threshold_p95`. |

> `perfil_negocio` se toma de **la misma fila del parquet** que devuelve §3.1, así que ambos endpoints siempre coinciden. Solo si el parquet no trae el perfil se usa `cluster_centroids.json → perfil_negocio` y, en último caso, las reglas de §2.5.

**Errores**

| HTTP | Caso |
|---|---|
| `404` | El medidor no está en `labels`, o tiene menos de 168 h de historia. |
| `503` | Falta un archivo o el clúster no tiene métricas o centroide. |
| `500` | Otro error, por ejemplo una falla del `consumption-service`. |

---

### 3.3. `PUT /clusters/characterize`

Recalcula la caracterización con el histórico actual. Usa PUT porque la operación es idempotente sobre los archivos (mismo histórico → mismo resultado).

**Qué hace** (`ClusterService.caracterizar`):

1. Lee la asignación medidor → clúster de `meta.json → labels`. **No reentrena el agrupamiento.**
2. Descarga del `consumption-service` la historia horaria de cada medidor (`GET /api/v1/consumption/series/hourly/{meter_no}`), con `CLUSTER_CONCURRENCIA` peticiones simultáneas (10 por defecto). La ventana es `fecha_desde`–`fecha_hasta`; si no se envía `fecha_desde`, se piden las últimas `CLUSTER_HISTORY_H` horas (2160 h = 90 días).
3. Descarta los medidores con menos de 168 h (`sin_datos`) o con huecos en alguna de las 168 franjas día-hora (`perfil_incompleto`).
4. Calcula el consumo mensual de cada medidor (kWh/h medio × 24 × 30.4) y los terciles q33/q66 **sobre los medidores**.
5. Calcula las métricas por clúster, el nivel de consumo y el perfil de negocio con las reglas de §2.5.
6. Si `persistir = true`, sobrescribe `cluster_metrics.parquet`, `cluster_centroids.json`, `resumen.json`, `terciles.json` y `descartados.json`. Si la corrida no produce métricas, no escribe nada y responde 422.

**Cuerpo** (`ClusterCharacterizationRequest`):

```json
{
  "persistir": true,
  "pct_drift": 95.0,
  "min_miembros": 1,
  "fecha_desde": "2026-09-01",
  "fecha_hasta": "2026-11-30"
}
```

| Campo | Tipo | Valor por defecto | Validación | Descripción |
|---|---|---|---|---|
| `persistir` | bool | `true` | — | Guardar los archivos. Con `false` solo devuelve el cálculo. |
| `pct_drift` | float | `95.0` | 50 ≤ x ≤ 99.9 | Percentil del umbral de desvío. |
| `min_miembros` | int | `1` | ≥ 1 | Mínimo de miembros con historia para caracterizar un clúster. |
| `fecha_desde`, `fecha_hasta` | string ISO o null | `null` | `YYYY-MM-DD` o fecha-hora ISO; desde < hasta | Ventana del histórico (hora local de Bogotá). |
| `sector`, `cod_retail` | string o null | `null` | Deben ir en `null` | Reservados. Hoy responden **422**: los medidores de `meta.json` no tienen sector ni comercializador asociados. |

**Respuesta `200`:** el mismo esquema de §3.1, con `escrita = persistir`. Con `persistir = false`, `ruta_parquet` y `ruta_centroides` son `null`.

**Errores**

| HTTP | Caso |
|---|---|
| `422` | Fecha inválida, `fecha_desde ≥ fecha_hasta`, `fecha_desde` en el futuro, `sector`/`cod_retail` enviados, o la corrida no produjo métricas. |
| `502` | Ningún medidor devolvió historia válida (`consumption-service` caído o ventana vacía). |
| `503` | Falta `meta.json` o `states.pt`. |

> Con 638 medidores la llamada hace 638 peticiones al `consumption-service`. Puede tardar varios segundos o minutos; conviene invocarla desde un job y no desde la UI.

---

### 3.4. `GET /clusters/centroids`

Devuelve `cluster_centroids.json`, el archivo que usa la inferencia para medir el desvío.

**Respuesta `200`** (`ClusterCentroidsResponse`):

```json
{
  "version": 1,
  "feature": "perfil_semanal_zscore_168",
  "pct_umbral": 95.0,
  "fallback_cluster": 2,
  "ruta": "app/model/artifacts/cluster_centroids.json",
  "clusters": {
    "0": {
      "z": [168 valores],
      "centro_kwh": [168 valores],
      "mean": 0.2183,
      "std": 0.0684,
      "n_miembros": 172,
      "drift_threshold_p95": 14.2202,
      "metricas": {
        "coc_dia_noche": 1.3022, "coc_habil_finde": 0.8427, "hora_pico": 20,
        "factor_carga": 0.6107, "media_kwh": 0.2169, "max_kwh": 0.3551,
        "nivel_consumo": "Medio", "perfil_id": 2, "perfil_nombre": "Hogar Permanente/Oficina"
      }
    }
  }
}
```

`clusters` es un objeto libre (`dict`). El archivo actual trae además `normalizacion` y `nivel_consumo_terciles` en la raíz, pero la respuesta no los incluye.

**Errores:** `503` si falta el archivo y `500` en otros casos. Lo mismo aplica a §3.5, §3.6 y §3.7.

---

### 3.5. `GET /clusters/resumen`

Devuelve `resumen.json` tal cual. El ejemplo es el archivo actual, generado fuera del servicio. Después de un `PUT /characterize` con `persistir = true`, las claves de `niveles` quedan en minúscula, se agrega `generado_en` y desaparece `coincidencia_labels`.

```json
{
  "n_clusters": 4,
  "n_con_metricas": 4,
  "niveles": { "Medio": 2, "Alto": 2 },
  "perfiles": { "2": 2, "3": 2 },
  "n_perfiles_distintos": 2,
  "n_medidores_validos": 638,
  "n_descartados": 0,
  "coincidencia_labels": 1.0
}
```

### 3.6. `GET /clusters/terciles`

Devuelve `terciles.json` tal cual. Después de un `PUT /characterize`, `definicion` pasa a ser `"consumo_mensual = kWh/h medio de la historia * 24 * 30.4"` (el mismo cálculo).

```json
{
  "q33": 86.4942,
  "q66": 164.8250,
  "n_base": 638,
  "definicion": "consumo_mensual = scale_n_json (kWh/h medio de la historia) * 24 * 30.4"
}
```

### 3.7. `GET /clusters/descartados`

Devuelve `descartados.json`: los medidores sin datos o con el perfil de 168 h incompleto. En el archivo actual, `fuente` es una ruta local de la máquina que lo generó; después de un `PUT /characterize` vale `"consumption-service"`.

```json
{
  "sin_datos": [],
  "perfil_incompleto": [],
  "fuente": "archivo: <ruta del CSV de origen>",
  "n_labels": 638,
  "n_descartados": 0
}
```

---

## 4. Brechas conocidas frente a la HU

| # | Brecha | Efecto | Criterio afectado |
|---|---|---|---|
| 1 | No hay ejecución programada (scheduler o cron) de `PUT /characterize`. | La caracterización no se repite sola. | CA1, CA3 |
| 2 | No se reentrena el agrupamiento con datos nuevos. | `labels` queda fijo y los medidores nuevos reciben 404 en §3.2. | CA3 |
| 3 | Con los artefactos actuales, los 4 clústeres solo caen en 2 perfiles distintos. | No se cumple el mínimo de 3 perfiles hasta recalcular con datos reales y, si hace falta, ajustar umbrales o k. | CA2 |
| 4 | No existe un endpoint para que el usuario confirme su perfil. | El usuario no puede validar el perfil. | CA4 |
| 5 | Los artefactos actuales se generaron fuera del servicio con otras reglas (R1–R5) y otros textos de recomendación. | Hasta el primer `PUT /characterize` con `persistir = true`, los nombres y recomendaciones vienen de esas reglas y no de §2.5. Ambos endpoints muestran lo mismo. | CA5 |
| 6 | Los filtros `sector` y `cod_retail` no están implementados. | Responden 422. | — |

### Propuesta (todavía no implementada): confirmación del perfil

```
POST /api/v1/clusters/perfil/{no_contrato}/{cod_retail}/confirmacion
{ "confirmado": true, "perfil_id_sugerido": null, "comentario": null }
→ 201 { "no_contrato": "...", "cluster_id": 0, "perfil_id": 2, "confirmado": true, "fecha": "2026-12-13T12:00:00-05:00" }
```
