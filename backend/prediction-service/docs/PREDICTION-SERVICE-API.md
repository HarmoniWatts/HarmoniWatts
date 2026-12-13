# Contrato REST: `prediction-service`

Este documento es el contrato completo de la API del `prediction-service` de HarmoniWatts, **tal como está implementada hoy** (rama `feature/HAR-109-caracterizacion-prediction-service`). Cubre:

- el pronóstico de consumo horario;
- el pronóstico frente al consumo real para el dashboard (HAR-25);
- la caracterización de perfiles por clúster (HU *Caracterización automática de perfil*, HAR-109);
- el estado del servicio y del modelo.

El detalle del modelo de caracterización (métricas, reglas de perfiles y desvío) está en [CLUSTERS-API.md](CLUSTERS-API.md). Swagger está disponible en `/docs` y el esquema OpenAPI generado por FastAPI en `/openapi.json`.

---

## 1. Convenciones

| Aspecto | Valor |
|---|---|
| Base URL | `http://<host>:8004` (`PORT`, por defecto 8004) |
| Prefijo de la API | `/api/v1` (los endpoints `/health` y `/ready` no lo llevan) |
| Formato | JSON (`application/json`) |
| Autenticación | Ninguna en el servicio. CORS abierto (`*`). |
| Fechas | ISO 8601 sin zona horaria, en hora local de Bogotá (`2026-12-14T00:00:00`). La historia del `consumption-service` llega en UTC y se convierte a Bogotá. `generado_en` va en UTC con zona (`+00:00`). |
| Unidades | Energía en kWh. Los valores horarios son kWh de esa hora. |
| Errores | Formato FastAPI: `{ "detail": "<mensaje>" }`. Las validaciones de Pydantic responden `422` con `detail` en forma de lista. |

### Códigos de error comunes

| HTTP | Excepción | Cuándo |
|---|---|---|
| `404` | `InsufficientHistoryError` | El medidor o contrato no tiene la historia mínima (504 h para predecir, 168 h para clústeres). |
| `404` | `KeyError` | El medidor no está en la asignación de clústeres (`meta.json → labels`). |
| `422` | Validación / `ParametroInvalidoError` | Parámetros fuera de rango o no aplicables. |
| `502` | `ConsumptionServiceError` | El `consumption-service` no devolvió datos útiles (solo en `PUT /clusters/characterize`). |
| `503` | `ModelNotLoadedError` | El modelo o un artefacto no está disponible. |
| `500` | Cualquier otra | `"Error interno del servicio"`. El detalle queda en el log. |

---

## 2. Resumen de endpoints

| Método | Ruta | Propósito |
|---|---|---|
| GET | `/health` | Liveness. |
| GET | `/ready` | Readiness (modelo y MongoDB). |
| GET | `/api/v1/prediction/contrato/{no_contrato}/{cod_retail}` | Pronóstico horario de un contrato. |
| GET | `/api/v1/prediction/contrato/{no_contrato}/{cod_retail}/pronostico` | Predicción frente a real, próximos días y confianza (dashboard). |
| GET | `/api/v1/prediction/{meter_no}` | Pronóstico horario de un medidor. ⚠️ Hoy responde 500 (ver §6). |
| POST | `/api/v1/prediction/batch` | Pronóstico de hasta 100 medidores. ⚠️ Ver §6. |
| GET | `/api/v1/prediction/model/status` | Estado del modelo cargado. |
| GET | `/api/v1/clusters/metrics` | Caracterización de todos los clústeres. |
| GET | `/api/v1/clusters/metrics/{no_contrato}/{cod_retail}` | Perfil y métricas del medidor de un contrato. |
| PUT | `/api/v1/clusters/characterize` | Recalcula la caracterización y, si se pide, guarda los artefactos. |
| GET | `/api/v1/clusters/centroids` | Centroides y umbrales de desvío. |
| GET | `/api/v1/clusters/resumen` | Resumen de la última caracterización. |
| GET | `/api/v1/clusters/terciles` | Cortes de los terciles de consumo mensual. |
| GET | `/api/v1/clusters/descartados` | Medidores excluidos de la caracterización. |

---

## 3. Salud del servicio

### 3.1. `GET /health`

Responde siempre que el proceso esté vivo.

```json
{ "status": "healthy", "service": "prediction-service", "model_uri": "app/model" }
```

### 3.2. `GET /ready`

Responde **200** en todos los casos; el estado va en el cuerpo.

| Cuerpo | Significado |
|---|---|
| `{ "status": "ready" }` | Modelo cargado y MongoDB conectado. |
| `{ "status": "not_ready", "reason": "mongodb_not_connected" }` | Sin conexión a MongoDB. |

> Si el modelo no carga, el servicio no arranca (el `lifespan` lanza `RuntimeError`), así que `reason: "model_not_loaded"` no se ve en la práctica.

---

## 4. Predicción (`/api/v1/prediction`)

**Modelo:** `CentralFTForecaster`, un modelo MLflow `pyfunc` que se carga desde `MLFLOW_MODEL_URI` (por defecto la carpeta local `app/model`). Recibe las últimas **504 h** de consumo horario (`MIN_HISTORY_H`) y devuelve hasta **168 h** de pronóstico (`HORIZONTE_HORAS`). Internamente asigna el medidor a un clúster y usa la red de ese clúster.

### 4.1. `GET /prediction/contrato/{no_contrato}/{cod_retail}`

Pronostica el consumo horario del medidor asociado a un contrato. El servicio pide 604 h al `consumption-service` (504 h + 20 % de margen) y usa las últimas 504.

| Parámetro | Dónde | Tipo | Obligatorio | Valor por defecto | Validación | Descripción |
|---|---|---|---|---|---|---|
| `no_contrato` | ruta | string | sí | — | — | Número de contrato. |
| `cod_retail` | ruta | string | sí | — | — | Código del comercializador. |
| `id_cliente` | query | int | no | `null` | — | Se guarda con la predicción. |
| `horizonte` | query | int | no | `168` | 24 ≤ x ≤ 168 | Horas a pronosticar. |
| `persistir` | query | bool | no | `true` | — | Guardar la predicción en MongoDB. |

**Respuesta `200`** (`PrediccionResponse`):

```json
{
  "no_contrat": "100245",
  "cod_comercializadora": "INELCA",
  "id_cliente": 12345,
  "meter_no": "MNF2C78E56FF",
  "generado_en": "2026-12-13T23:10:05.123456+00:00",
  "horizonte_horas": 168,
  "modelo": { "nombre": "CentralFTForecaster", "version": "model" },
  "predicciones": [
    { "timestamp": "2026-12-14T00:00:00", "consumo_estimado_kwh": 0.182, "intervalo_confianza_inf": null, "intervalo_confianza_sup": null },
    { "timestamp": "2026-12-14T01:00:00", "consumo_estimado_kwh": 0.164, "intervalo_confianza_inf": null, "intervalo_confianza_sup": null }
  ],
  "metadatos": {
    "modelo_utilizado": "CentralFTForecaster",
    "version_modelo": "model",
    "model_uri": "app/model",
    "duracion_ms": 412
  },
  "id_prediccion": "675c9f1e8b3a2c0012ab34cd"
}
```

| Campo | Tipo | Descripción |
|---|---|---|
| `no_contrat` | string | Número de contrato. El nombre del campo es `no_contrat`, sin la "o" final. |
| `cod_comercializadora` | string | Código del comercializador. |
| `id_cliente` | int o null | El valor recibido en la query. |
| `meter_no` | string | Medidor del contrato, según el `consumption-service`. |
| `generado_en` | string ISO (UTC) | Momento de la generación. |
| `horizonte_horas` | int | Número de predicciones devueltas. |
| `modelo` | object | `nombre` y `version` (la versión es el último segmento de `MLFLOW_MODEL_URI`). |
| `predicciones[]` | array | Una entrada por hora, en orden cronológico. `intervalo_confianza_*` hoy siempre es `null`. |
| `metadatos` | object | Modelo, URI y duración en ms. |
| `id_prediccion` | string o null | `_id` del documento en MongoDB; `null` si `persistir = false`. |

**Errores:** `404` si hay menos de 504 h de historia; `503` si el modelo no está cargado; `500` en otros casos (incluida una falla del `consumption-service`).

---

### 4.2. `GET /prediction/contrato/{no_contrato}/{cod_retail}/pronostico`

Alimenta el gráfico de consumo frente a predicción del dashboard (HAR-25). No guarda nada.

- **Histórico (backtest):** el modelo se ejecuta con la historia que había *antes* de los últimos `dias_pasados` días, y su pronóstico se compara hora a hora con el consumo real de esos días.
- **Futuro:** el modelo se ejecuta con las 504 h más recientes. El rango usa el percentil 80 del error absoluto del backtest por hora del día; sin backtest, el rango es ±30 % del estimado.
- **Confianza:** WAPE (error porcentual ponderado) de los totales de cada bloque de 24 h del backtest. Alto si es ≤ 15 %, medio si es ≤ 30 %, bajo en otro caso o si no hay backtest.

| Parámetro | Dónde | Tipo | Obligatorio | Valor por defecto | Validación | Descripción |
|---|---|---|---|---|---|---|
| `no_contrato` | ruta | string | sí | — | — | Número de contrato. |
| `cod_retail` | ruta | string | sí | — | — | Código del comercializador. |
| `dias_pasados` | query | int | no | `7` | 0 ≤ x ≤ 7 | Días de predicción frente a real. Con 0 no hay backtest. |
| `dias_futuros` | query | int | no | `7` | 1 ≤ x ≤ 7 | Días a pronosticar. |

El servicio pide `(504 + 24·dias_pasados) × 1.15` horas de historia. Si hay menos de las necesarias para el backtest, este se acorta; con menos de 24 h de backtest, `historico` sale vacío.

**Respuesta `200`** (`PronosticoResponse`):

```json
{
  "no_contrato": "100245",
  "cod_comercializadora": "INELCA",
  "meter_no": "MNF2C78E56FF",
  "generado_en": "2026-12-13T23:10:05.123456+00:00",
  "ultima_lectura": "2026-12-13T17:00:00",
  "modelo": { "nombre": "CentralFTForecaster", "version": "model" },
  "historico": [
    { "timestamp": "2026-12-06T18:00:00", "real_kwh": 0.351, "estimado_kwh": 0.322 }
  ],
  "futuro": [
    { "timestamp": "2026-12-13T18:00:00", "estimado_kwh": 0.338, "inferior_kwh": 0.271, "superior_kwh": 0.405 }
  ],
  "confianza": {
    "nivel": "alto",
    "error_diario_pct": 9.4,
    "error_horario_pct": 21.7,
    "dias_evaluados": 7,
    "horas_evaluadas": 168,
    "metodo": "WAPE de los totales diarios en los días evaluados (alto ≤ 15 %, medio ≤ 30 %)"
  },
  "metadatos": { "duracion_ms": 655, "horas_historia": 773 }
}
```

| Campo | Tipo | Descripción |
|---|---|---|
| `ultima_lectura` | string ISO | Última hora con lectura real. |
| `historico[]` | array | `real_kwh` y `estimado_kwh` por hora del backtest. Puede ir vacío. |
| `futuro[]` | array | `estimado_kwh`, `inferior_kwh` (≥ 0) y `superior_kwh` por hora. `24·dias_futuros` elementos. |
| `confianza.nivel` | string | `alto`, `medio` o `bajo`. |
| `confianza.error_diario_pct`, `error_horario_pct` | float o null | WAPE en %; `null` sin backtest. |
| `confianza.dias_evaluados`, `horas_evaluadas` | int | Tamaño del backtest. |
| `metadatos.horas_historia` | int | Horas de historia recibidas. |

**Errores:** `404` si hay menos de 504 h de historia; `503` si el modelo no está cargado; `500` en otros casos.

---

### 4.3. `GET /prediction/{meter_no}`

Pronóstico horario por número de medidor. Usa `GET /api/v1/consumption/series/hourly/{meter_no}` del `consumption-service`.

| Parámetro | Dónde | Tipo | Obligatorio | Valor por defecto | Validación |
|---|---|---|---|---|---|
| `meter_no` | ruta | string | sí | — | — |
| `horizonte` | query | int | no | `168` | 24 ≤ x ≤ 168 |
| `persistir` | query | bool | no | `true` | — |

**Respuesta esperada `200`:** `PrediccionResponse` (§4.1).

> ⚠️ **Hoy responde siempre 500.** El servicio no devuelve `no_contrat`, `cod_comercializadora` ni `id_cliente`, que el esquema exige, y con `persistir = true` además llama a `guardar_prediccion` sin los argumentos `no_contrato`, `cod_retail` e `id_cliente`. Ver §6.

---

### 4.4. `POST /prediction/batch`

Pronostica varios medidores en secuencia con la lógica de §4.3.

**Cuerpo** (`BatchPrediccionRequest`):

```json
{ "meters": ["MNF2C78E56FF", "MNDF509DCC7B"], "horizonte": 168, "persistir": false }
```

| Campo | Tipo | Valor por defecto | Validación |
|---|---|---|---|
| `meters` | string[] | — | 1 a 100 elementos |
| `horizonte` | int | `168` | 24 ≤ x ≤ 168 |
| `persistir` | bool | `true` | — |

**Respuesta `200`** (`BatchPrediccionResponse`):

```json
{
  "total_medidores": 2,
  "exitosos": 1,
  "fallidos": 0,
  "omitidos": [
    { "meter_no": "MNDF509DCC7B", "motivo": "Medidor/Contrato MNDF509DCC7B tiene 120 h de historia; se requieren al menos 504 h" }
  ],
  "resultados": [
    {
      "meter_no": "MNF2C78E56FF",
      "estado": "ok",
      "generado_en": "2026-12-13T23:10:05.123456+00:00",
      "horizonte_horas": 168,
      "modelo": { "nombre": "CentralFTForecaster", "version": "model" },
      "predicciones": [ { "timestamp": "2026-12-14T00:00:00", "consumo_estimado_kwh": 0.182 } ],
      "metadatos": { "...": "..." },
      "id_prediccion": null
    }
  ]
}
```

| Campo | Descripción |
|---|---|
| `omitidos[]` | Medidores sin historia suficiente (`meter_no`, `motivo`). |
| `resultados[]` | `estado: "ok"` con la predicción, o `estado: "error"` con `mensaje`. |
| `exitosos`, `fallidos` | Conteos de `ok` y `error`. Los omitidos no cuentan en ninguno. |

Un error de un medidor no hace fallar la petición. **Errores:** `503` si el modelo no está cargado; `500` en otros casos.

> ⚠️ Con `persistir = true`, todos los medidores terminan en `estado: "error"` por el mismo problema de §4.3. Con `persistir = false` funciona.

---

### 4.5. `GET /prediction/model/status`

**Respuesta `200`** (`ModelStatusResponse`):

```json
{
  "nombre": "CentralFTForecaster",
  "version": "model",
  "uri": "app/model",
  "cargado": true,
  "horizonte_horas": 168,
  "min_history_horas": 504
}
```

**Errores:** `503` (`"Modelo no cargado"`).

---

## 5. Caracterización de perfiles (`/api/v1/clusters`)

Resumen de los endpoints. Los esquemas completos, los ejemplos y el modelo de perfiles están en [CLUSTERS-API.md](CLUSTERS-API.md).

### 5.1. `GET /clusters/metrics`

Devuelve la caracterización guardada en `cluster_metrics.parquet`. No recalcula nada.

**Respuesta `200`** (`ClusterCharacterizationResponse`): `n_clusters`, `n_clusters_con_metricas`, `escrita` (siempre `false`), `ruta_parquet`, `ruta_centroides` y `clusters[]`. Cada elemento de `clusters[]` es un `ClusterMetricsItem`: métricas del centroide, `consumo_mensual`, `nivel_consumo` (`bajo`/`medio`/`alto`), `perfil_id`, `perfil_nombre`, `recomendacion` y la mediana y rango intercuartílico de los miembros.

**Errores:** `503` si falta un artefacto.

### 5.2. `GET /clusters/metrics/{no_contrato}/{cod_retail}`

El usuario ve su perfil. Usa las últimas 604 h del contrato (mínimo 168 h).

**Respuesta `200`** (`MeterClusterMetricsResponse`): `meter_no`, `cluster_id`, `metricas_medidor` (incluye `consumo_mensual`), `metricas_cluster` (fila completa del parquet), `perfil_negocio` (`perfil_id`, `perfil_nombre`, `recomendacion`, `nivel_consumo`), `distancia_centroide` y `drift`.

`perfil_negocio` sale de la misma fila del parquet que §5.1, así que ambos endpoints coinciden.

**Errores:** `404` si el medidor no está en `labels` o tiene menos de 168 h; `503` si falta un artefacto.

### 5.3. `PUT /clusters/characterize`

Recalcula la caracterización con la historia horaria de los medidores de `meta.json → labels`. No reentrena el agrupamiento.

**Cuerpo** (`ClusterCharacterizationRequest`):

```json
{ "persistir": true, "pct_drift": 95.0, "min_miembros": 1, "fecha_desde": "2026-09-01", "fecha_hasta": null }
```

| Campo | Valor por defecto | Validación |
|---|---|---|
| `persistir` | `true` | Si es `true`, sobrescribe parquet, centroides, `resumen.json`, `terciles.json` y `descartados.json`. |
| `pct_drift` | `95.0` | 50 ≤ x ≤ 99.9 |
| `min_miembros` | `1` | ≥ 1 |
| `fecha_desde`, `fecha_hasta` | `null` | ISO; desde < hasta. Sin `fecha_desde` se usan las últimas `CLUSTER_HISTORY_H` horas. |
| `sector`, `cod_retail` | `null` | Reservados: si se envían, `422`. |

**Respuesta `200`:** `ClusterCharacterizationResponse` con `escrita = persistir`.

**Errores:** `422` si hay parámetros inválidos o la corrida no produce métricas; `502` si ningún medidor devuelve historia; `503` si falta un artefacto.

### 5.4. Lectura de artefactos

| Endpoint | Archivo | Contenido |
|---|---|---|
| `GET /clusters/centroids` | `cluster_centroids.json` | `version`, `feature`, `pct_umbral`, `fallback_cluster`, `ruta` y `clusters{id: {z[168], mean, std, n_miembros, drift_threshold_p95, perfil_negocio, …}}`. |
| `GET /clusters/resumen` | `resumen.json` | Conteo de clústeres, niveles y perfiles; medidores válidos y descartados. |
| `GET /clusters/terciles` | `terciles.json` | `q33`, `q66` (kWh/mes), `n_base`, `definicion`. |
| `GET /clusters/descartados` | `descartados.json` | `sin_datos[]`, `perfil_incompleto[]`, `fuente`, `n_labels`, `n_descartados`. |

**Errores:** `503` si el archivo no existe.

---

## 6. Problemas conocidos

| # | Endpoint | Problema | Efecto |
|---|---|---|---|
| 1 | `GET /prediction/{meter_no}` | La respuesta no trae `no_contrat`, `cod_comercializadora` ni `id_cliente`, que `PrediccionResponse` exige. | Siempre 500 (falla la validación de la respuesta). |
| 2 | `GET /prediction/{meter_no}`, `POST /prediction/batch` | `predecir_medidor` llama a `guardar_prediccion` sin `no_contrato`, `cod_retail` ni `id_cliente`. | Con `persistir = true`: 500 en §4.3 y `estado: "error"` para todos los medidores en §4.4. |
| 3 | `PredictionRepository` | Guarda el medidor como `serie_medidor`, pero `obtener_ultima_prediccion` y `listar_predicciones` filtran por `id_medidor`. | Esas consultas no encuentran nada. Hoy ningún endpoint las usa. |
| 4 | §5.2 | El mensaje de `InsufficientHistoryError` siempre dice "se requieren al menos 504 h", aunque el mínimo de ese endpoint es 168 h. | Mensaje engañoso en el 404. |
| 5 | `ContratoPrediccionRequest` | Está definido pero ningún endpoint lo usa, y sus valores por defecto quedaron como tuplas por comas finales. | Ninguno hoy. |
| 6 | `predicciones[].intervalo_confianza_*` | Nunca se calculan. | Siempre `null`. El rango está en §4.2. |

Brechas funcionales de la caracterización frente a la HU: ver [CLUSTERS-API.md §4](CLUSTERS-API.md#4-brechas-conocidas-frente-a-la-hu).

---

## 7. Dependencias y configuración

### 7.1. Servicios externos

| Dependencia | Uso |
|---|---|
| `consumption-service` (`CONSUMPTION_SERVICE_URL`, por defecto `http://localhost:8003`) | `GET /api/v1/consumption/series/raws/{no_contrato}/{cod_retail}?hours=N` → `{ "serie_medidor": "...", "data": [{ "timestamp", "kwh", "meter_no" }] }` (§4.1, §4.2, §5.2). `GET /api/v1/consumption/series/hourly/{meter_no}?hours=N` → `{ "labels": [...], "values_kwh": [...] }` (§4.3, §4.4, §5.3). Un 404 se trata como historia vacía. |
| MongoDB (`MONGODB_URL`, base `MONGODB_DATABASE`) | Colección `MONGODB_COLLECTION_PREDICCIONES` (`predicciones_consumo`). Documento: `no_contrato`, `cod_comercializadora`, `id_cliente`, `serie_medidor`, `fecha_generacion` (UTC), `horizonte_horas`, `predicciones[]`, `metadatos_prediccion`. |
| Modelo MLflow (`MLFLOW_MODEL_URI`) | Carpeta local `app/model` o `models:/<nombre>@<alias>` con `MLFLOW_TRACKING_URI`. |
| Artefactos de clústeres | `app/model/artifacts/`: `meta.json`, `states.pt`, `cluster_model.joblib`, `cluster_metrics.parquet`, `cluster_centroids.json`, `resumen.json`, `terciles.json`, `descartados.json`. |

### 7.2. Variables de entorno

| Variable | Valor por defecto | Descripción |
|---|---|---|
| `PORT` | `8004` | Puerto HTTP. |
| `CONSUMPTION_SERVICE_URL` | `http://localhost:8003` | URL base del `consumption-service`. |
| `MONGODB_URL` / `MONGODB_DATABASE` / `MONGODB_COLLECTION_PREDICCIONES` | `mongodb://localhost:27017` / `harmoniwatts` / `predicciones_consumo` | Persistencia de predicciones. |
| `MLFLOW_MODEL_URI` | `app/model` | Ubicación del modelo. |
| `HTTP_TIMEOUT_SEC` | `30` | Timeout HTTP. |
| `HORIZONTE_HORAS` | `168` | Horizonte por defecto. |
| `MIN_HISTORY_H` | `504` | Historia mínima para predecir. |
| `CLUSTER_HISTORY_H` | `2160` | Ventana por defecto de `PUT /clusters/characterize` (90 días). |
| `CLUSTER_CONCURRENCIA` | `10` | Peticiones simultáneas al `consumption-service` en la caracterización. |
