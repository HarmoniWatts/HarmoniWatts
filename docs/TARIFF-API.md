# Contrato REST — Tariff Service HarmoniWatts

Documento de referencia para la API del **tariff-service**: tarifas activas, extracción desde comercializadoras y administración de asignaciones. Complementa la visión de [ARQUITECTURA-HarmoniWatts.md](ARQUITECTURA-HarmoniWatts.md).

**Estado de cada endpoint** (columna *Estado* en el resumen de la sección 8):

| Estado | Significado |
|--------|-------------|
| **Implementado** | Existe en el código (`app/api/routes/`) y el contrato describe su comportamiento real. |
| **Planeado** | Parte del diseño objetivo; aún no existe en el código (o está comentado). |

---

## 1. Por qué varios endpoints (alineación con SOLID)

| Principio | Cómo ayuda este diseño |
|-----------|-------------------------|
| **S — Single Responsibility** | Cada recurso HTTP responde a **una razón de cambio**: tarifas activas (consultas del presente), extracción (ingesta desde fuentes externas), administración (CRUD y asignación). Evolucionan y se versionan por separado. |
| **O — Open/Closed** | Nuevos tipos de tarifas, comercializadoras o formatos de extracción se añaden como nuevos endpoints o nuevos campos, sin romper a los consumidores existentes. |
| **I — Interface Segregation** | El dashboard o orquestador consume solo `current`, `daily-bands`, `current-franja` y `high-franja`; el panel administrativo consume `extraction/*` y `admin/*`. |
| **D — Dependency Inversion** | Los routers son **finos**: delegan en servicios (`TarifaActivaService`, `FranjaService`, `AlertaTarifaService`, `ExtractionService`) que reciben repositorios y selectores por inyección (`Depends`). La lógica de negocio (selección de tipo de tarifa, resolución hora→franja, detección de franja alta) vive en los servicios, no en los controladores. |

La UI puede llamar los recursos de **activas** en paralelo; los de **históricas** solo cuando se abre el módulo de análisis; los de **extracción** solo desde el panel administrativo.

### Dependencias internas del servicio

| Componente | Responsabilidad |
|------------|-----------------|
| `TarifaRepository` | Acceso a datos de tarifas, períodos, valores, componentes y configuraciones horarias. |
| `ClienteRepository` | Obtención de datos del cliente (comercializadora, mercado, nivel, estrato, CS). |
| `TarifaSelector` | Selección del tipo de tarifa (A, B, C, D) según reglas CREG 119/2007 y consumo del cliente. |
| `TarifaActivaService` | Lógica de tarifa vigente completa. |
| `FranjaService` | Lógica de precios por hora y franja actual. |
| `AlertaTarifaService` | Detección de ventanas de alta tarifa. |
| `ExtractionService` | Pipeline de extracción de PDFs y persistencia. |
| `ExtractionStateStore` | Seguimiento del estado de las extracciones en background. |

---

## 2. Convenciones generales

| Aspecto | Convención |
|---------|------------|
| **Prefijo** | `/api/v1` (versionado explícito; cambios incompatibles → `/api/v2`). Los routers declaran `/tariff/active` y `/tariff/extraction`; el prefijo `/api/v1` se aplica al montarlos en la app. |
| **Formato** | JSON; `Content-Type: application/json`. |
| **Autenticación** | Objetivo: `Authorization: Bearer <access_token>` (JWT del auth-service). El `id_cliente` de la ruta debe coincidir con el del token (`403` si no). **Estado actual:** la validación está comentada en `active.py` (dependencia `get_current_cliente`); hoy cualquier `id_cliente` puede consultarse sin token. Debe habilitarse antes de producción. |
| **Fecha de negocio** | Query `fecha` con formato **`YYYY-MM-DD`** en la zona horaria del cliente (`America/Bogota`). Si se omite, el backend interpreta **“hoy”** según esa TZ. |
| **Unidades** | Energía en **kWh** (decimal). Dinero en **COP** (decimal). Precio unitario en **COP/kWh**. |
| **Consumo mensual** | Todos los endpoints de tarifas activas aceptan el query opcional `consumo_mensual_kwh` (decimal, kWh). Se entrega al `TarifaSelector`, que lo usa para elegir la tarifa aplicable al cliente cuando depende del consumo. Si se omite, el selector aplica su criterio por defecto. |
| **Tipos de hora** | `tipo_hora` toma los valores `VALLE`, `MEDIA`, `PICO`. |
| **Franjas** | `codigo_franja` es `F1`…`F8` y **depende de la comercializadora**. |
| **Timezones** | Las fechas/horas en la respuesta se expresan en `America/Bogota`. |
| **Paginación** | Endpoints que devuelven listas largas usan `limit` y `offset`. Respuesta incluye `total`, `limit`, `offset`. |
| **Errores** | Cuerpo JSON común objetivo: `{ "code": "...", "message": "...", "details": {} }`. Códigos HTTP: `400` validación, `401` no autenticado, `403` sin acceso al recurso/cliente, `404` recurso no encontrado, `409` conflicto, `422` fecha u operación no aplicable, `500` error interno, `503` dependencia no disponible. **Estado actual:** FastAPI responde `{ "detail": "..." }` (y `422` para errores de validación de Pydantic); el formato común requiere un *exception handler* global. |

---

## 3. Endpoints — Tarifas Activas

Todos los endpoints de esta sección son `GET` y comparten estos query parameters opcionales, además de los propios de cada uno:

| Parámetro | Descripción |
|-----------|-------------|
| `consumo_mensual_kwh` | Consumo mensual del cliente en kWh (ver sección 2). |

### 3.1. Tarifa vigente completa del cliente — *Implementado*

**`GET /api/v1/tariff/active/current/{id_cliente}`**

Entrega la tarifa activa del cliente, incluyendo cabecera, período vigente, valor de monomía (si aplica), valores por hora y componentes del CU.

**Path parameters**

| Parámetro | Obligatorio | Descripción |
|-----------|:-----------:|-------------|
| `id_cliente` | Sí | ID del cliente (debe coincidir con el del JWT). |

**Query parameters**

| Parámetro | Obligatorio | Descripción |
|-----------|:-----------:|-------------|
| `fecha` | No | Día a consultar (`YYYY-MM-DD`). Default: hoy (TZ cliente). |
| `consumo_mensual_kwh` | No | Consumo mensual en kWh. Se usa para determinar el tipo de tarifa (A, B, C, D) según reglas CREG. Si se omite, se asume consumo = CS. |

**Respuesta `200 OK`** (`TarifaActivaResponse`)

```json
{
  "id_cliente": 4,
  "fecha_consulta": "2024-04-10",
  "tarifa": {
    "id_tarifa": 3,
    "codigo_tarifa": "CALI_N1_1_A_ENERTOTAL",
    "nombre_tarifa": "Tarifa CALI Nivel 1.1 - tipo A",
    "cod_comercializadora": "ENERTOTAL",
    "cod_mercado": "CALI",
    "cod_nivel": "N1_1",
    "cod_tipo_tarifa": "A",
    "resolucion_regulatoria": "CREG 119/2007, CREG 101/2023"
  },
  "periodo": {
    "id_periodo_tarifario": 3131,
    "anio": 2024,
    "mes": 4,
    "fecha_inicio": "2024-04-01",
    "fecha_fin": "2024-04-30",
    "numero_version": 1,
    "estado": "PUBLICADA",
    "fecha_publicacion": "2024-04-01"
  },
  "cod_configuracion_horaria": "CH00",
  "monomia": {
    "valor": 854.38,
    "unidad": "COP/kWh",
    "tipo": "CU"
  },
  "valores": [
    {
      "hora": 1,
      "codigo_franja": "F1",
      "tipo_hora": "VALLE",
      "valor": 854.38,
      "unidad": "COP/kWh"
    }
  ],
  "componentes": [
    { "cod_componente": "Cm",  "valor": 48.99 },
    { "cod_componente": "Dm",  "valor": 254.70 },
    { "cod_componente": "Gm",  "valor": 425.57 },
    { "cod_componente": "PRm", "valor": 75.17 },
    { "cod_componente": "Rm",  "valor": 7.10 },
    { "cod_componente": "Tm",  "valor": 54.27 },
    { "cod_componente": "Cfmj","valor": 8839.00 }
  ]
}
```

**Notas**

- `es_estimado`, `es_fallback`, `meses_desfase` y `estado_periodo` indican el origen: publicada del mes, estimada del mes o publicada de un mes anterior (hasta 6).
- `estado` del período: `BORRADOR`, `PUBLICADA`, `SUPERADA`, `ANULADA`.
- `monomia` es **opcional** (`null` cuando la tarifa no tiene valor único). Su `tipo` es `CU` (Costo Unitario) u otro concepto como `CU_BASE`, `CU_APLICADO`.
- `valores` y `componentes` son listas (vacías si no aplican). Un cliente con solo monomía recibe `valores: []` y `monomia` con el valor.
- El código de franja (`F1`…`F8`) depende de la comercializadora.

**Errores**

- `404`: el cliente no tiene tarifa vigente para la fecha.
- `403`: el `id_cliente` no coincide con el del JWT (cuando se habilite la autenticación).

---

### 3.2. Precios de las 24 horas del día — *Implementado*

**`GET /api/v1/tariff/active/daily-bands/{id_cliente}`**

**Query parameters**

| Parámetro | Obligatorio | Descripción |
|-----------|:-----------:|-------------|
| `fecha` | No | Día (`YYYY-MM-DD`). Default: hoy. |
| `consumo_mensual_kwh` | No | Consumo mensual en kWh (para determinar el tipo de tarifa). |

**Respuesta `200 OK`** (`PreciosDiaResponse`)

```json
{
  "id_cliente": 4,
  "fecha": "2024-04-10",
  "precios": [
    { "hora": 1, "codigo_franja": "F1", "tipo_hora": "VALLE", "precio": 854.38, "unidad": "COP/kWh" },
    { "hora": 2, "codigo_franja": "F1", "tipo_hora": "VALLE", "precio": 854.38, "unidad": "COP/kWh" },
    { "hora": 24, "codigo_franja": "F1", "tipo_hora": "VALLE", "precio": 854.38, "unidad": "COP/kWh" }
  ],
  "monomia": {
    "valor": 867.79,
    "unidad": "COP/kWh",
    "tipo": "CU"
  }
}
```

**Notas**

- `precios` trae 24 elementos (hora 1..24) para tarifas con franjas horarias.
- `es_estimado` es `true` cuando el mes aún no está publicado y los precios son de su tarifa estimada. Aplica también a la ruta por contrato (3.2.1).
- `monomia` es opcional: valor único de referencia (CU sin desglose horario). Puede venir `null`.
- Hora 1 = 00:00–01:00; hora 24 = 23:00–24:00.
- **Comportamiento actual:** si `precios` viene vacío (cliente solo con monomía) el endpoint responde `404`. Pendiente decidir si debe responder `200` con `precios: []` y `monomia` poblada.

**Errores**

- `404`: no se encontraron precios para el cliente.

---

### 3.2.1. Precios de las 24 horas del día por contrato — *Implementado*

**`GET /api/v1/tariff/active/daily-bands/contrato/{no_contrato}/{cod_comercializadora}`**

Igual que 3.2, pero identifica al cliente por su clave de negocio (`cliente.no_contrato` + `cliente.cod_comercializadora`) en lugar de `id_cliente`. Lo consume el **optimization-service**, que trabaja siempre por contrato (ver [OPTIMIZATION-SERVICE-API.md](OPTIMIZATION-SERVICE-API.md)).

**Path parameters**

| Parámetro | Obligatorio | Descripción |
|-----------|:-----------:|-------------|
| `no_contrato` | Sí | Número de contrato del cliente. |
| `cod_comercializadora` | Sí | Código de la comercializadora (p. ej. `ENERTOTAL`). |

**Query parameters**: los mismos de 3.2 (`fecha`, `consumo_mensual_kwh`).

**Respuesta `200 OK`**: `PreciosDiaResponse`, el mismo cuerpo de 3.2. `id_cliente` es el cliente resuelto a partir del contrato.

**Errores**

- `404`: `"No existe cliente con contrato {no_contrato}/{cod_comercializadora}"`.
- `404`: `"No se encontraron precios para el contrato {no_contrato}/{cod_comercializadora}"`.

**Notas**

- Sin autenticación, como el resto de endpoints de tarifas activas (ver sección 2). Si se habilita el JWT de usuario, esta ruta debe aceptar también llamadas entre servicios, porque optimization-service la invoca desde el batch diario y desde eventos, sin usuario.

---

### 3.3. Franja horaria actual y su precio — *Implementado*

**`GET /api/v1/tariff/active/current-franja/{id_cliente}`**

Franja vigente en el instante de la consulta (o en la hora indicada).

**Query parameters**

| Parámetro | Obligatorio | Descripción |
|-----------|:-----------:|-------------|
| `hora` | No | Hora específica (entero 1–24). Default: hora actual. Fuera de rango → `422`. |
| `consumo_mensual_kwh` | No | Consumo mensual en kWh. |

**Respuesta `200 OK`** (`FranjaActualResponse`)

```json
{
  "id_cliente": 4,
  "fecha": "2024-04-10",
  "hora_actual": 14,
  "codigo_franja": "F2",
  "tipo_hora": "MEDIA",
  "precio": 867.81,
  "unidad": "COP/kWh"
}
```

**Errores**

- `404`: no se encontró franja actual para el cliente.

---

### 3.4. Próxima ventana de alta tarifa — *Implementado*

**`GET /api/v1/tariff/active/high-franja/{id_cliente}`**

Detecta la próxima ventana horaria de alta tarifa dentro del horizonte (franja PICO o el tramo más caro del día).

**Query parameters**

| Parámetro | Obligatorio | Descripción |
|-----------|:-----------:|-------------|
| `horizonte_horas` | No | Horas a futuro (1–24). Default: `12`. |
| `umbral_pico` | No | `true` = solo franjas de tipo `PICO`; `false` = tramo de mayor precio del horizonte. Default: `true`. |
| `consumo_mensual_kwh` | No | Consumo mensual en kWh. |

**Respuesta `200 OK`** (con franja alta detectada) (`ProximaFranjaAltaResponse`)

```json
{
  "id_cliente": 4,
  "fecha": "2024-04-10",
  "hora_actual": 14,
  "hay_franja_alta": true,
  "codigo_franja": "F4",
  "tipo_hora": "PICO",
  "hora_inicio": 19,
  "hora_fin": 21,
  "duracion_horas": 3,
  "precio_max": 877.99,
  "precio_valle_referencia": 854.38,
  "ahorro_potencial": 70.83,
  "unidad": "COP/kWh",
  "mensaje": "Franja de alta tarifa de 3 hora(s) desde las 19:00 hasta las 21:00."
}
```

**Respuesta `200 OK`** (sin franja alta)

```json
{
  "id_cliente": 4,
  "fecha": "2024-04-10",
  "hora_actual": 14,
  "hay_franja_alta": false,
  "mensaje": "No se detectó una franja de alta tarifa en el horizonte"
}
```

**Notas**

- `hora_inicio` y `hora_fin` son horas 1–24 con extremos inclusivos (19→21 = 3 horas).
- `precio_valle_referencia` es el precio mínimo del día.
- `ahorro_potencial` = `(precio_max - precio_valle_referencia) * duracion_horas`.
- Si `hay_franja_alta=false`, los campos de la ventana se omiten o van `null`; `mensaje` siempre está presente.

**Errores**

- `404`: no se pudo analizar las tarifas del cliente.

---

### 3.5. Tarifas por ubicación de la vivienda — *Implementado*

Variante de los endpoints anteriores que **no requiere un registro en `cliente`**: la tarifa se resuelve con la ciudad (municipio + mercado) y el estrato configurados en *Mi vivienda* (`vivienda.id_zona`, `vivienda.cod_mercado`, `vivienda.estrato`). Es lo que consume el frontend (módulo **Tarifas** y adaptador del dashboard). Solo recibe ciudad, mercado y estrato; ningún dato personal.

**Reglas de selección**

- La vivienda es residencial (`R`). El consumo de subsistencia sale de la altura del municipio: 130 kWh/mes (≥ 1000 m.s.n.m.) o 173 kWh/mes.
- El tipo de tarifa (A/B/C/D) lo decide `TarifaSelector` (CREG 119/2007) con `consumo_mensual_kwh` si se envía.
- Si la comercializadora no publicó ese tipo para el mercado, se usa la tipo **A**; si no hay nivel `N1_1`, se usa el siguiente nivel residencial (`N1_2_1_3`, `N1_2`, `N1_2_50`). En ambos casos `seleccion.nota` lo explica.

#### `GET /api/v1/tariff/ubicacion/ciudades`

Catálogo de municipios con su mercado de comercialización (filas de `mercado_zona`).

```json
[
  { "id_zona": 2, "cod_mercado": "CALI", "municipio": "Santiago de Cali", "departamento": "Valle del Cauca",
    "altura": 1018, "nombre_mercado": "Mercado EMCALI Cali", "operador_red": "EMCALI" }
]
```

#### `GET /api/v1/tariff/ubicacion/tarifa`

| Parámetro | Obligatorio | Descripción |
|-----------|:-----------:|-------------|
| `id_zona` | Sí | Municipio. |
| `cod_mercado` | Sí | Mercado; la pareja debe existir en `ciudades` (si no, `404`). |
| `estrato` | Sí | 1–6. |
| `fecha` | No | `YYYY-MM-DD`. Default: hoy (`America/Bogota`). |
| `consumo_mensual_kwh` | No | Consumo del mes en kWh. |

**Respuesta `200 OK`** (`TarifaUbicacionResponse`): `fecha`, `ciudad`, `seleccion`, `tarifa`, `periodo`, `monomia`, `precios` (24 elementos como en 3.2, con `tipo_hora`), `componentes` (como en 3.1) y `es_estimado`: `true` cuando el mes aún no está publicado y se devuelve su tarifa estimada.

```json
{
  "fecha": "2026-09-15",
  "ciudad": { "id_zona": 7, "cod_mercado": "BOGOTA", "municipio": "Bogotá D.C.", "...": "..." },
  "seleccion": {
    "estrato": 3, "cs_kwh_mes": 130,
    "cod_tipo_tarifa_solicitado": "B", "cod_tipo_tarifa_aplicado": "A", "cod_nivel": "N1_1",
    "nota": "No hay tarifa tipo B publicada para el mercado Mercado Enel Bogotá; se muestra la tipo A."
  },
  "tarifa": { "codigo_tarifa": "BOGOTA_N1_1_A_ENERTOTAL", "...": "..." },
  "periodo": { "anio": 2026, "mes": 9, "numero_version": 1, "estado": "PUBLICADA", "...": "..." },
  "monomia": { "valor": 654.04, "unidad": "COP/kWh", "tipo": "CU" },
  "precios": [ { "hora": 1, "codigo_franja": "F1", "tipo_hora": "VALLE", "precio": 860.23, "unidad": "COP/kWh" } ],
  "componentes": [ { "cod_componente": "Gm", "valor": 435.41 } ]
}
```

**Errores:** `404` ubicación no válida o sin período publicado ni estimado para la fecha; `422` parámetros inválidos.

#### `GET /api/v1/tariff/ubicacion/calendario`

Mismos parámetros de ubicación más `anio` (obligatorio). Devuelve los 12 meses con `publicado`, `estimado` (sin publicar, pero con tarifa estimada), `numero_version`, `versiones`, `fecha_publicacion`, `precio_min`, `precio_max`, `precio_promedio` (del día, COP/kWh) y `monomia`.

---

## 4. Endpoints — Extracción desde Comercializadora

Prefijo de ruta: `/api/v1/tariff/extraction`. La extracción es **asíncrona**: el `POST` registra la tarea y responde de inmediato; el cliente consulta el progreso por polling.

### 4.1. Extracción manual (por rango de fechas) — *Implementado*

**`POST /api/v1/tariff/extraction/manual`**

Descarga y procesa PDFs de tarifas de la comercializadora en un rango de fechas. Corre en segundo plano (`BackgroundTasks`).

**Body (JSON)** (`ExtraccionManualRequest`)

```json
{
  "comercializadora_cod": "ENERTOTAL",
  "fecha_inicio": "2024-01-01",
  "fecha_fin": "2024-01-31",
  "urls_pdf": null
}
```

| Campo | Obligatorio | Descripción |
|-------|:-----------:|-------------|
| `comercializadora_cod` | Sí | Código de la comercializadora. |
| `fecha_inicio` | Sí | Inicio del rango (`YYYY-MM-DD`). |
| `fecha_fin` | Sí | Fin del rango (`YYYY-MM-DD`); debe ser ≥ `fecha_inicio`. |
| `urls_pdf` | No | URLs específicas de PDFs. **Actualmente se acepta en el request pero el router no lo envía al servicio.** |

**Respuesta** (`ExtraccionResponse`)

```json
{
  "id_extraccion": "manual_a1b2c3d4",
  "estado": "pendiente",
  "modo": "manual",
  "tarifas_extraidas": 0,
  "tarifas_insertadas": 0,
  "errores": [],
  "fecha_inicio": "2024-01-01",
  "fecha_fin": "2024-01-31",
  "mensaje": "Extracción iniciada en segundo plano"
}
```

**Notas**

- `id_extraccion` = `manual_` + 8 caracteres hexadecimales.
- Código HTTP objetivo: `202 Accepted`. **Actualmente** el decorador no fija `status_code`, por lo que responde `200`.
- El estado se guarda en `ExtractionStateStore` bajo ese `id_extraccion`.

**Errores**

- `422`: `fecha_fin < fecha_inicio` (el validador de Pydantic rechaza el body; FastAPI responde `422`, no `400`).
- `404`: comercializadora no encontrada (objetivo; hoy el error se refleja en el estado `error` de la extracción).

---

### 4.2. Consultar estado de una extracción — *Implementado*

**`GET /api/v1/tariff/extraction/estado/{id_extraccion}`**

El cliente hace polling cada X segundos hasta que el estado sea `completado` o `error`.

**Respuesta `200 OK`** (`ExtraccionResponse`)

```json
{
  "id_extraccion": "manual_a1b2c3d4",
  "estado": "completado",
  "modo": "manual",
  "tarifas_extraidas": 6,
  "tarifas_insertadas": 6,
  "errores": [],
  "fecha_inicio": "2024-01-01",
  "fecha_fin": "2024-01-31",
  "mensaje": "Extracción completada"
}
```

**Estados posibles:** `pendiente`, `en_proceso`, `completado`, `error`.

- En `error`, `errores` contiene el mensaje de la excepción y `mensaje` = `Error: <detalle>`.
- `modo` es `manual` (el enum `ModoExtraccion` también define `automatica`, reservado).

**Errores**

- `404`: `Extracción no encontrada: {id_extraccion}`.

---

## 5. Endpoints — Tarifas Históricas — *Implementado*

### 5.1. Tarifas de un mes

**`GET /api/v1/tariff/historical/{anio}/{mes}`**

**Query parameters**

| Parámetro | Obligatorio | Descripción |
|-----------|-------------|-------------|
| `comercializadora` | No | Filtrar por comercializadora. |
| `mercado` | No | Filtrar por mercado. |
| `nivel` | No | Filtrar por nivel de tensión. |
| `tipo_tarifa` | No | Filtrar por tipo de tarifa (A, B, C, D). |

**Respuesta `200 OK`**

```json
{
  "anio": 2025,
  "mes": 10,
  "total_tarifas": 1,
  "tarifas": [
    {
      "codigo": "CALI-N1_1-A",
      "nombre_tarifa": "CALI N1_1 tipo A",
      "cod_comercializadora": "ENERTOTAL",
      "cod_mercado": "CALI",
      "cod_nivel": "N1_1",
      "cod_tipo_tarifa": "A",
      "resolucion_regulatoria": null,
      "numero_version": 1,
      "fecha_inicio": "2025-10-01",
      "fecha_fin": "2025-10-31",
      "fecha_publicacion": null,
      "configuracion_horaria": "CH00",
      "monomia": { "valor": 888.43, "unidad": "COP/kWh", "tipo": "CU" },
      "valores": [
        { "codigo_franja": "F1", "tipo_hora": "VALLE", "valor": 874.09, "unidad": "COP/kWh", "horas": [1, 2, 3, 4, 24] }
      ],
      "componentes": [ { "cod_componente": "Gm", "valor": 387.07 } ]
    }
  ]
}
```

### 5.2. Tendencias de precios

**`GET /api/v1/tariff/historical/trends`**

**Query parameters**

| Parámetro          | Obligatorio | Descripción |
|--------------------|-------------|-------------|
| `mercado`          | Sí          | Código del mercado (ej. META). |
| `nivel`            | Sí          | Código del nivel de tensión (ej. N1_2_1_3). |
| `tipo_tarifa`      | No          | Tipo de tarifa (A, B, C, D). Default: A. |
| `comercializadora` | No          | Código de la comercializadora. |
| `desde`            | No          | Inicio del rango (se usa el mes). Default: 12 meses antes de hasta. |
| `hasta`            | No          | Fin del rango (se usa el mes). Default: último mes publicado. |


**Respuesta `200 OK`**

```json
{
  "cod_comercializadora": "ENERTOTAL",
  "mercado": "META",
  "nivel": "N1_2_1_3",
  "tipo_tarifa": "A",
  "desde": { "anio": 2025, "mes": 1 },
  "hasta": { "anio": 2025, "mes": 4 },
  "unidad": "COP/kWh",
  "serie": [
    { "anio": 2025, "mes": 1, "precio_promedio": 765.08, "precio_min": 745.2, "precio_max": 780.1, "variacion": null, "meses_omitidos": 0, "configuracion": "CH00" }
  ],
  "meses_faltantes": [],
  "tendencia_anual": 1.83,
  "precio_min_12m": 745.2,
  "precio_max_12m": 795.0,
  "advertencias": []
}
```

### 5.3. Comparar dos períodos

**`GET /api/v1/tariff/historical/compare`**

**Query parameters**

| Parámetro          | Obligatorio | Descripción |
|--------------------|-------------|-------------|
| `mercado`          | Sí          | Código del mercado (ej. META). |
| `nivel`            | Sí          | Código del nivel de tensión (ej. N1_2_1_3). |
| `periodo_a`        | Sí          | Formato YYYY-MM |
| `periodo_b`        | Sí          | Formato YYYY-MM |
| `tipo_tarifa`      | No          | Tipo de tarifa (A, B, C, D). Default: A. |
| `comercializadora` | No          | Código de la comercializadora. |


**Respuesta `200 OK`**

```json
{
  "cod_comercializadora": "ENERTOTAL",
  "mercado": "CALI",
  "nivel": "N1_1",
  "tipo_tarifa": "A",
  "periodo_a": { "anio": 2025, "mes": 9, "numero_version": 1 },
  "periodo_b": { "anio": 2025, "mes": 10, "numero_version": 1 },
  "configuracion_a": "CH00",
  "configuracion_b": "CH00",
  "configuracion_distinta": false,
  "unidad": "COP/kWh",
  "precio_promedio_a": 880.12,
  "precio_promedio_b": 888.43,
  "variacion_total": 0.94,
  "variacion_monomia": { "a": 880.0, "b": 888.43, "diferencia": 8.43, "porcentaje": 0.96 },
  "variacion_horas": [ ... ],
  "variacion_tipo_hora": [ ... ],
  "variacion_componentes": [ ... ],
  "advertencias": []
}
```

---

## 6. Endpoints — Administración (*Planeado*)

> Ningún endpoint de esta sección existe aún en el código.

### 6.1. Asignar tarifa a un cliente

**`POST /api/v1/tariff/admin/assign`**

Asigna manualmente una tarifa a un cliente.

**Body (JSON)**

```json
{
  "id_cliente": 4,
  "codigo_tarifa": "CALI_N1_1_A_ENERTOTAL",
  "fecha_asignacion": "2024-04-01"
}
```

**Respuesta `200 OK`**

```json
{
  "id_tarifa_usuario": 100,
  "id_cliente": 4,
  "codigo_tarifa": "CALI_N1_1_A_ENERTOTAL",
  "fecha_asignacion": "2024-04-01",
  "activa": true,
  "mensaje": "Tarifa asignada correctamente"
}
```

**Errores**

- `400`: la tarifa no está vigente para la fecha.
- `404`: cliente o tarifa no encontrados.
- `409`: tarifa ya asignada al cliente.

---

### 6.2. Listar comercializadoras

**`GET /api/v1/tariff/admin/comercializadoras`**

**Respuesta `200 OK`**

```json
{
  "total": 2,
  "items": [
    { "cod_comercializadora": "ENERTOTAL", "nombre": "ENERTOTAL S.A. E.S.P.", "nit": "900.039.901-5", "activo": true },
    { "cod_comercializadora": "VATIA",     "nombre": "VATIA S.A.S.",          "nit": "901.234.567-8", "activo": true }
  ]
}
```

---

### 6.3. Listar mercados

**`GET /api/v1/tariff/admin/mercados`**

**Query parameters**

| Parámetro | Obligatorio | Descripción |
|-----------|:-----------:|-------------|
| `cod_comercializadora` | No | Filtrar por comercializadora. |

**Respuesta `200 OK`**

```json
{
  "total": 19,
  "items": [
    { "cod_mercado": "CALI", "nombre_mercado": "Mercado EMCALI Cali", "cod_or": "OR_EMCALI", "activo": true }
  ]
}
```

---

## 7. Códigos de error comunes

| Código | Significado | Ejemplo |
|--------|-------------|---------|
| `400` | Validación de entrada | Tarifa no vigente para la fecha de asignación |
| `401` | Token inválido o ausente | Falta `Authorization: Bearer` |
| `403` | Sin permisos | Consultar tarifa de otro cliente |
| `404` | Recurso no encontrado | Cliente/tarifa/extracción no existe |
| `409` | Conflicto | Tarifa ya asignada al cliente |
| `422` | Validación de parámetros o fecha no aplicable | `hora=25`, `fecha_fin < fecha_inicio` |
| `500` | Error interno | Fallo en el pipeline de extracción |
| `503` | Servicio no disponible | Comercializadora caída |

**Formato del error (objetivo):**

```json
{
  "code": "TARIFF_NOT_FOUND",
  "message": "No se encontró tarifa vigente para el cliente 4 en la fecha 2024-04-10",
  "details": {
    "id_cliente": 4,
    "fecha": "2024-04-10"
  }
}
```

**Formato actual (FastAPI por defecto):**

```json
{ "detail": "No se encontró tarifa vigente para el cliente 4" }
```

---

## 8. Resumen de rutas

| Método | Ruta | Responsabilidad | Estado |
|--------|------|-----------------|--------|
| `GET` | `/api/v1/tariff/active/current/{id_cliente}` | Tarifa vigente completa | Implementado |
| `GET` | `/api/v1/tariff/active/daily-bands/{id_cliente}` | Precios de 24 horas | Implementado |
| `GET` | `/api/v1/tariff/active/daily-bands/contrato/{no_contrato}/{cod_comercializadora}` | Precios de 24 horas por contrato (optimization-service) | Implementado |
| `GET` | `/api/v1/tariff/active/current-franja/{id_cliente}` | Franja actual y precio | Implementado |
| `GET` | `/api/v1/tariff/active/high-franja/{id_cliente}` | Próxima ventana de alta tarifa | Implementado |
| `GET` | `/api/v1/tariff/ubicacion/ciudades` | Catálogo de municipios + mercado | Implementado |
| `GET` | `/api/v1/tariff/ubicacion/tarifa` | Tarifa vigente por ciudad y estrato (24 h) | Implementado |
| `GET` | `/api/v1/tariff/ubicacion/calendario` | Tarifas publicadas mes a mes | Implementado |
| `POST` | `/api/v1/tariff/extraction/manual` | Extracción manual por rango | Implementado |
| `GET` | `/api/v1/tariff/extraction/estado/{id}` | Estado de una extracción | Implementado |
| `GET` | `/api/v1/tariff/historical/{anio}/{mes}` | Tarifas publicadas de un mes | Implementado |
| `GET` | `/api/v1/tariff/historical/trends` | Tendencia de precios de una tarifa | Implementado |
| `GET` | `/api/v1/tariff/historical/compare` | Comparar dos períodos | Implementado |
| `POST` | `/api/v1/tariff/admin/assign` | Asignar tarifa a cliente | Planeado |
| `GET` | `/api/v1/tariff/admin/comercializadoras` | Listar comercializadoras | Planeado |
| `GET` | `/api/v1/tariff/admin/mercados` | Listar mercados | Planeado |

---

## 9. Próximos pasos sugeridos

1. **Habilitar autenticación JWT** en los endpoints de activas (descomentar `get_current_cliente` y la validación `id_cliente`) y proteger `extraction/*` y `admin/*` con rol administrativo. La ruta `daily-bands/contrato/...` (3.2.1) la llaman otros servicios sin JWT de usuario: debe protegerse con el token entre servicios (`X-Service-Token`), como los endpoints `/api/v1/internal/**` de vivienda-api y electrodomesticos-api.
2. **Alinear códigos de respuesta**: `202 Accepted` en `POST /extraction/manual`; decidir si `daily-bands` devuelve `200` con `precios: []` para clientes solo-monomía en lugar de `404`.
3. **Handler global de errores** para emitir el formato común `{ code, message, details }`.
4. **Publicar OpenAPI 3** (YAML) con los mismos esquemas y enums (`VALLE`, `MEDIA`, `PICO`, `ModoExtraccion`, …). FastAPI ya lo genera en `/openapi.json`; exportarlo al repositorio.
5. **Definir caché** por recurso: `current`, `daily-bands` y `current-franja` pueden usar `Cache-Control: max-age=300` (5 min); `high-franja` depende de la hora actual, por lo que conviene un TTL corto.
6. **Rate limiting** en endpoints de escritura (`extraction/*`, `admin/assign`).
7. **Persistir el estado de extracciones** si `ExtractionStateStore` es en memoria, para que sobreviva a reinicios y a varios workers.
8. **Versionado de la lógica CREG**: cuando cambie la norma, publicar `/api/v2` para `active/current` manteniendo `/api/v1` en modo compatibilidad.
9. **Instrumentar métricas**: latencia por endpoint, tasa de error, frecuencia de extracciones fallidas.

---

*Última actualización: 2026-10-13 — contrato alineado con `active.py`, `extraction.py` y sus esquemas; sección de administración marcada como planeada.*
