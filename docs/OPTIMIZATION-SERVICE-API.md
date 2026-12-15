# Contrato REST: `optimization-service`

Este documento es el contrato de la API del `optimization-service` de HarmoniWatts, **tal como está implementada hoy** (rama `feature/HAR-29-optimization-service`). Cubre:

- las ventanas de oportunidad (mejor hora para usar cada electrodoméstico desplazable);
- los períodos críticos de precio del día;
- la clasificación de cargas (fijas u optimizables);
- las recomendaciones y las decisiones del usuario (aceptar, rechazar, ajustar);
- el plan horario;
- los procesos en segundo plano: el batch diario y los eventos de RabbitMQ.

Swagger está disponible en `/docs` y el esquema OpenAPI generado por FastAPI en `/openapi.json`. La colección de Postman está en [`postman/HarmoniWatts optimization-service.postman_collection.json`](../backend/optimization-service/postman/HarmoniWatts%20optimization-service.postman_collection.json).

---

## 1. Convenciones

| Aspecto | Valor |
|---|---|
| Base URL | `http://<host>:8008` (puerto de `uvicorn` en el `Dockerfile`) |
| Prefijo de la API | `/api/v1/optimization` |
| Formato | JSON (`application/json`) |
| Autenticación | Ninguna en el servicio. La autenticación del usuario final se hace antes, en el gateway o en el frontend. |
| Identificación del cliente | Siempre por contrato: `{no_contrato}/{cod_retail}`, donde `cod_retail` es el código de la comercializadora (`cod_comercializadora`). |
| Horas | `"HH:MM"` en hora local de Bogotá (`America/Bogota`). |
| Fechas | `"YYYY-MM-DD"`. "Hoy" es la fecha del servidor. |
| Moneda | COP. El campo `ahorro_estimado_eur` también está en **COP**: el nombre viene de la tabla `recomendacion` existente (ver §9). |
| Errores | Formato FastAPI: `{ "detail": "<mensaje>" }`. Las validaciones de Pydantic responden `422` con `detail` en forma de lista. |

### Códigos de error comunes

| HTTP | Origen | Cuándo |
|---|---|---|
| `404` | `NotFoundError` | El contrato no existe en `vivienda-api`; o, en `aceptar`, `rechazar` y `ajustar`, la recomendación no existe o pertenece a otro contrato. |
| `422` | `InvalidInputError` / validación | Hora con formato inválido en `ajustar`, `id_recomendacion` no numérico o parámetros fuera de rango. |
| `502` | `httpx.HTTPStatusError` | Un servicio externo respondió con error, incluido un `401` por `X-Service-Token` mal configurado. Mensaje: `"Error del servicio externo <host>: HTTP <código>"`. |
| `502` | `httpx.RequestError` | Un servicio externo no responde. Mensaje: `"Servicio externo no disponible: <host>"`. |
| `500` | Cualquier otra | Error no controlado (por ejemplo, PostgreSQL caído). |

> El `prediction-service` es una excepción: si responde `404` (historia insuficiente) o `503` (modelo no cargado), el cálculo sigue usando solo los precios.

---

## 2. Resumen de endpoints

Todas las rutas llevan el prefijo `/api/v1/optimization`.

| Método | Ruta | Propósito | Llama a otros servicios |
|---|---|---|---|
| GET | `/oportunidades/{no_contrato}/{cod_retail}` | Ranking de ventanas de oportunidad guardadas. | No |
| POST | `/oportunidades/{no_contrato}/{cod_retail}/recalcular` | Recalcula ventanas y recomendaciones del contrato. | Sí |
| GET | `/periodos-criticos/{no_contrato}/{cod_retail}` | Franjas de precio crítico de hoy. | Sí |
| GET | `/cargas-flexibles/{no_contrato}/{cod_retail}` | Electrodomésticos y su clasificación. | Sí |
| GET | `/recomendaciones/{no_contrato}/{cod_retail}` | Recomendaciones del contrato. | No |
| POST | `/recomendaciones/{no_contrato}/{cod_retail}/{id_recomendacion}/aceptar` | Acepta una recomendación. | No |
| POST | `/recomendaciones/{no_contrato}/{cod_retail}/{id_recomendacion}/rechazar` | Rechaza una recomendación. | No |
| POST | `/recomendaciones/{no_contrato}/{cod_retail}/{id_recomendacion}/ajustar` | Acepta una recomendación con otra hora. | No |
| GET | `/recomendaciones/{no_contrato}/{cod_retail}/{id_recomendacion}/simulacion` | Valida una hora alternativa. | No |
| POST | `/recomendaciones/{no_contrato}/{cod_retail}/lote/aceptar` | Acepta varias recomendaciones. | No |
| GET | `/plan/{no_contrato}/{cod_retail}` | Plan horario del contrato para una fecha. | No |
| GET | `/decisiones/{no_contrato}/{cod_retail}` | Historial de decisiones del contrato. | No |

Los endpoints que **no** llaman a otros servicios leen lo que dejó el último recálculo. Un contrato que nunca se recalculó devuelve listas vacías. El recálculo se hace con el endpoint `POST .../recalcular`, el batch diario o un evento (§8).

---

## 3. Oportunidades (`/oportunidades`)

Una **ventana de oportunidad** es la hora más barata del día para usar un electrodoméstico desplazable, comparada con su hora habitual.

### 3.1. `GET /oportunidades/{no_contrato}/{cod_retail}`

Devuelve las ventanas guardadas del contrato, ordenadas por `puntuacion` de mayor a menor.

| Parámetro | Dónde | Tipo | Obligatorio | Valor por defecto | Validación | Descripción |
|---|---|---|---|---|---|---|
| `no_contrato` | ruta | string | sí | — | — | Número de contrato. |
| `cod_retail` | ruta | string | sí | — | — | Código de la comercializadora. |
| `id_electro` | query | int | no | `null` | — | Filtra por electrodoméstico. |
| `limite` | query | int | no | `10` | 1 ≤ x ≤ 50 | Máximo de ventanas devueltas. |
| `incluir_no_accionables` | query | bool | no | `false` | — | Incluye las ventanas con `confort_comprometido = true`. |

**Respuesta `200`**: lista de ventanas.

```json
[
  {
    "id_ventana": 101,
    "id_electro": 7,
    "nombre_electro": "Lavadora",
    "hora_inicio": "02:00",
    "hora_fin": "03:00",
    "dias_semana": ["monday"],
    "ahorro_cop": 185.4,
    "ahorro_pct": 32.5,
    "impacto_confort": "bajo",
    "confort_comprometido": false,
    "motivo_confort": null,
    "puntuacion": 0.6625
  }
]
```

| Campo | Descripción |
|---|---|
| `hora_inicio`, `hora_fin` | Franja de una hora sugerida. |
| `dias_semana` | Día del cálculo, en inglés y en minúsculas (ver §9). |
| `ahorro_cop` | Ahorro por uso: `(precio_habitual − precio_ventana) × kWh`, en COP. Nunca es negativo. |
| `ahorro_pct` | Ahorro relativo al precio de la hora habitual, en %. |
| `impacto_confort` | `"bajo"` si se puede desplazar; `"alto"` si la mejor hora es la habitual o no hay horas desplazables. |
| `confort_comprometido` | `true` cuando `impacto_confort = "alto"`. Estas ventanas no generan recomendaciones. |
| `puntuacion` | Entre 0 y 1. Combina ahorro y confort según el balance ahorro/confort (hoy fijo en 50, ver §9). |

### 3.2. `POST /oportunidades/{no_contrato}/{cod_retail}/recalcular`

Recalcula las ventanas y las recomendaciones del contrato en el momento, sin esperar al batch diario. No lleva cuerpo.

Pasos:

1. Pide el contexto del contrato a `vivienda-api` (cliente, vivienda y consumo mensual) y sus electrodomésticos activos a `electrodomesticos-api`.
2. Pide a `tariff-service` los 24 precios de hoy y a `prediction-service` el consumo horario estimado de las próximas `HORIZONTE_HORAS` (48).
3. Calcula una ventana por electrodoméstico desplazable. Los fijos y los que no tienen una ventana compatible se registran como descartados en MongoDB.
4. **Reemplaza** en PostgreSQL las ventanas de hoy del contrato y guarda el cálculo completo en MongoDB (`ventanas_calculadas`).
5. **Reemplaza** las recomendaciones `pendiente` de hoy con las ventanas accionables. Las recomendaciones ya aceptadas o rechazadas se conservan.

**Respuesta `200`**:

```json
{ "no_contrato": "73894", "cod_retail": "ENERTOTAL", "ventanas": 3, "recomendaciones": 2 }
```

| HTTP | Cuándo |
|---|---|
| `404` | El contrato no existe en `vivienda-api`, o `electrodomesticos-api` no encuentra la vivienda. |
| `502` | `tariff-service` no tiene precios para el contrato (`404`), o falla un servicio externo. |

---

## 4. Períodos críticos (`/periodos-criticos`)

### 4.1. `GET /periodos-criticos/{no_contrato}/{cod_retail}`

Calcula en el momento las franjas de precio crítico de **hoy** a partir de los precios de `tariff-service`. El resultado no se guarda.

Una hora es crítica si su precio está en el 20 % más caro del día (percentil 80 de las horas que tienen precio). Las horas críticas consecutivas se agrupan en una sola franja.

**Respuesta `200`**:

```json
[
  { "hora_inicio": 18, "hora_fin": 22, "precio_promedio": 812.35 }
]
```

| Campo | Descripción |
|---|---|
| `hora_inicio` | Hora del día en que empieza la franja (0–23). Entero, no `"HH:MM"`. |
| `hora_fin` | Hora en que termina, exclusiva (1–24). `22` significa hasta las 22:00. |
| `precio_promedio` | Promedio del precio de la franja, en COP/kWh. |

| HTTP | Cuándo |
|---|---|
| `404` | El contrato no existe. |
| `502` | `tariff-service` no tiene precios o no responde. |

---

## 5. Cargas flexibles (`/cargas-flexibles`)

### 5.1. `GET /cargas-flexibles/{no_contrato}/{cod_retail}`

Lista los electrodomésticos activos del contrato y su clasificación, a partir del campo `esDesplazable` de `electrodomesticos-api`. El resultado no se guarda.

**Respuesta `200`**:

```json
[
  { "id_electro": 7, "nombre": "Lavadora", "clasificacion": "optimizable", "horas_desplazables": 3 },
  { "id_electro": 9, "nombre": "Nevera", "clasificacion": "fijo", "horas_desplazables": 0 }
]
```

| Campo | Descripción |
|---|---|
| `clasificacion` | `"optimizable"` si el electrodoméstico es desplazable; si no, `"fijo"`. |
| `horas_desplazables` | `HORAS_DESPLAZABLES_DEFAULT` (3) para los optimizables, porque `electrodomesticos-api` no expone este dato; `0` para los fijos. |

---

## 6. Recomendaciones (`/recomendaciones`)

Una recomendación es una ventana accionable de hoy convertida en propuesta para el usuario. Se guarda en la tabla `recomendacion` y pasa por estos estados:

| Estado | Cómo se llega |
|---|---|
| `pendiente` | Al crearse en un recálculo. |
| `aplicada` | El usuario la acepta o la ajusta. |
| `descartada` | El usuario la rechaza. |

Cada recomendación tiene **una sola** decisión (`decisionrecomendacion.id_recomendacion` es `UNIQUE`). Una nueva decisión sobre la misma recomendación reemplaza a la anterior; por ejemplo, ajustar después de aceptar.

Cada decisión además:

- se guarda con su detalle en MongoDB (`detalle_decisiones`);
- publica un evento en RabbitMQ (§8.3).

Si MongoDB o RabbitMQ fallan, el error queda en el log y la petición responde igual, porque la decisión ya está guardada en PostgreSQL.

### 6.1. `GET /recomendaciones/{no_contrato}/{cod_retail}`

Devuelve todas las recomendaciones del contrato en cualquier estado, ordenadas por `prioridad` y luego por `fecha_propuesta`.

**Respuesta `200`**:

```json
[
  {
    "id_recomendacion": 15,
    "id_vivienda": 3,
    "id_electro": 7,
    "fecha_propuesta": "2026-12-14",
    "hora_inicio_sugerida": "02:00",
    "hora_fin_sugerida": "03:00",
    "ahorro_estimado_eur": 185.4,
    "impacto_confort": 1,
    "prioridad": 1,
    "estado": "pendiente"
  }
]
```

| Campo | Descripción |
|---|---|
| `ahorro_estimado_eur` | Ahorro estimado **en COP** (ver §9). |
| `impacto_confort` | `1` = bajo, `3` = alto. |
| `prioridad` | `1` = alta (ahorro > 30 % e impacto bajo), `2` = media (ahorro > 15 %), `3` = baja. |
| `estado` | `pendiente`, `aplicada` o `descartada`. |

### 6.2. `POST .../{id_recomendacion}/aceptar`

Acepta la recomendación: el estado pasa a `aplicada` y la decisión a `aceptar`. No lleva cuerpo.

**Respuesta `200`**: la decisión guardada, con todas las columnas de `decisionrecomendacion`.

```json
{
  "id_decision": 42,
  "id_recomendacion": 15,
  "decision": "aceptar",
  "fecha_decision": "2026-12-14T13:05:22.481000",
  "hora_ajustada": null,
  "feedback_usuario": null,
  "calificacion": null,
  "valor_ajustado_ahorro": null,
  "alternativas_descartadas": null,
  "restricciones_aplicadas": null,
  "modelo_usado": null,
  "motivo_rechazo": null
}
```

`fecha_decision` va en UTC y sin zona horaria.

| HTTP | Cuándo |
|---|---|
| `404` | La recomendación no existe o pertenece a otro contrato: `"Recomendación 15 no encontrada para el contrato"`. |
| `422` | `id_recomendacion` no es un entero. |

### 6.3. `POST .../{id_recomendacion}/rechazar`

Rechaza la recomendación: el estado pasa a `descartada` y la decisión a `rechazar`. No lleva cuerpo.

| Parámetro | Dónde | Tipo | Obligatorio | Descripción |
|---|---|---|---|---|
| `motivo` | query | string | no | Se guarda en `motivo_rechazo` (máximo 255 caracteres). |

**Respuesta `200`**: la decisión, con el mismo formato que en §6.2, `"decision": "rechazar"` y `motivo_rechazo` relleno. Los errores son los mismos que en §6.2.

### 6.4. `POST .../{id_recomendacion}/ajustar`

Acepta la recomendación con otra hora: el estado pasa a `aplicada` y la decisión a `ajustar`. No lleva cuerpo.

| Parámetro | Dónde | Tipo | Obligatorio | Descripción |
|---|---|---|---|---|
| `hora` | query | string | sí | Hora elegida por el usuario, `HH:MM`. |

**Respuesta `200`**: la decisión, con el mismo formato que en §6.2, `"decision": "ajustar"` y `"hora_ajustada": "02:00:00"` (con segundos).

| HTTP | Cuándo |
|---|---|
| `404` | Igual que en §6.2. |
| `422` | Falta `hora`, o no tiene formato de hora: `"Hora inválida: '25:00'. Formato esperado HH:MM"`. |

### 6.5. `GET .../{id_recomendacion}/simulacion`

Comprueba si una hora alternativa es válida antes de ajustar. No guarda nada.

| Parámetro | Dónde | Tipo | Obligatorio | Descripción |
|---|---|---|---|---|
| `hora` | query | string | sí | Hora a simular, `HH:MM`. |

**Respuesta `200`**:

```json
{ "valida": true, "hora": "04:00", "ahorro_estimado_eur": 185.4, "restricciones_aplicadas": [] }
```

Si la hora no es válida, `valida` es `false` y `restricciones_aplicadas` es `["hora_fuera_rango"]`.

Si la recomendación no existe o es de otro contrato, responde **`200`** (no `404`):

```json
{ "valida": false, "error": "Recomendacion no encontrada" }
```

```json
{ "valida": false, "error": "Recomendacion no pertenece al contrato" }
```

### 6.6. `POST .../lote/aceptar`

Acepta varias recomendaciones. Cada una se procesa por separado: si una falla, las demás se aceptan igual.

**Cuerpo**: arreglo JSON de IDs.

```json
[15, 16, 99]
```

**Respuesta `200`**: un resultado por ID, en el mismo orden.

```json
[
  { "id_recomendacion": 15, "success": true, "id_decision": 42 },
  { "id_recomendacion": 16, "success": true, "id_decision": 43 },
  { "id_recomendacion": 99, "success": false, "error": "Recomendación 99 no encontrada para el contrato" }
]
```

---

## 7. Plan horario y decisiones

### 7.1. `GET /plan/{no_contrato}/{cod_retail}`

Arma un plan con las ventanas guardadas del contrato. Las ordena por ahorro de mayor a menor y asigna cada hora de inicio a un solo electrodoméstico. Cada llamada guarda una fila nueva en `plan_horario`.

| Parámetro | Dónde | Tipo | Obligatorio | Descripción |
|---|---|---|---|---|
| `fecha` | query | string | sí | Fecha del plan, `YYYY-MM-DD`. |

**Respuesta `200`**:

```json
{
  "fecha": "2026-12-14",
  "plan": [
    { "id_electrodomestico": 7, "hora_inicio": "02:00", "hora_fin": "03:00" }
  ]
}
```

| HTTP | Cuándo |
|---|---|
| `422` | Falta `fecha`. |
| `500` | `fecha` no tiene el formato `YYYY-MM-DD` (falla al guardar el plan). |

### 7.2. `GET /decisiones/{no_contrato}/{cod_retail}`

Historial de decisiones del contrato, de la más reciente a la más antigua.

**Respuesta `200`**:

```json
[
  {
    "id_decision": 42,
    "id_recomendacion": 15,
    "decision": "ajustar",
    "fecha_decision": "2026-12-14T13:05:22.481000",
    "hora_ajustada": "02:00",
    "feedback_usuario": null,
    "calificacion": null,
    "motivo_rechazo": null
  }
]
```

`decision` toma los valores `aceptar`, `rechazar` o `ajustar`.

---

## 8. Integraciones

### 8.1. Servicios que consume

| Servicio | Endpoint | Autenticación | Si falla |
|---|---|---|---|
| `vivienda-api` | `GET /api/v1/internal/contratos/{noContrato}/{codComercializadora}` | `X-Service-Token` | `404` → `404`; otro error → `502` |
| `vivienda-api` | `GET /api/v1/internal/contratos` (solo el batch) | `X-Service-Token` | Se cancela el batch |
| `electrodomesticos-api` | `GET /api/v1/internal/contratos/{noContrato}/{codComercializadora}/electrodomesticos` | `X-Service-Token` | `404` → `404`; otro error → `502` |
| `tariff-service` | `GET /api/v1/tariff/active/daily-bands/contrato/{no_contrato}/{cod_comercializadora}?fecha=&consumo_mensual_kwh=` | Ninguna | `502` |
| `prediction-service` | `GET /api/v1/prediction/contrato/{no_contrato}/{cod_retail}?horizonte=48&persistir=false` | Ninguna | `404`/`503` → sigue sin predicción; otro error → `502` |

Los endpoints `/api/v1/internal/**` de `vivienda-api` y `electrodomesticos-api` exigen la cabecera `X-Service-Token` con el valor de `HW_SERVICE_TOKEN`. Los tres servicios deben tener el **mismo** valor. Si falta o no coincide, esos servicios responden `401` y este servicio responde `502`.

### 8.2. Eventos que consume (RabbitMQ)

Cola `optimization-events` (durable), enlazada al exchange topic `harmoniwatts` (`RABBITMQ_EXCHANGE`).

| Routing key | Acción |
|---|---|
| `tarifa.publicada` | Recalcula. |
| `prediccion.generada` | Recalcula. |
| `preferencias.actualizadas` | Recalcula. |
| `electrodomestico.actualizado` | Recalcula. |

Qué se recalcula:

- Si el mensaje trae `no_contrato` y `cod_retail` (o `cod_comercializadora`), solo ese contrato.
- Si no, todos los contratos activos.

Un mensaje que no es JSON, o cuyo recálculo falla, se descarta sin reencolar y el error queda en el log. Si RabbitMQ no está disponible al arrancar, el servicio funciona igual, pero no recalcula por eventos.

Ejemplo de mensaje:

```json
{ "no_contrato": "73894", "cod_comercializadora": "ENERTOTAL" }
```

### 8.3. Eventos que publica

Se publican en el exchange `harmoniwatts` como mensajes persistentes.

| Routing key | Cuándo |
|---|---|
| `recomendacion.aceptada` | §6.2 y §6.6 |
| `recomendacion.rechazada` | §6.3 |
| `recomendacion.ajustada` | §6.4 |

Cuerpo:

```json
{ "no_contrato": "73894", "cod_retail": "ENERTOTAL", "id_recomendacion": 15 }
```

### 8.4. Batch diario

Todos los días a las `BATCH_HORA`:00 (05:00, zona `America/Bogota`), el servicio recalcula todos los contratos activos que devuelve `vivienda-api`, con el mismo proceso de §3.2. Si un contrato falla, los demás siguen.

### 8.5. Persistencia

| Almacén | Tabla o colección | Quién la crea |
|---|---|---|
| PostgreSQL | `ventana_oportunidad`, `periodo_critico`, `clasificacion_carga`, `plan_horario` | El servicio, al arrancar (`create_all`). |
| PostgreSQL | `recomendacion`, `decisionrecomendacion` | Scripts SQL. Requiere la migración [`migrations/001_recomendacion_contrato.sql`](../backend/optimization-service/migrations/001_recomendacion_contrato.sql). |
| MongoDB | `ventanas_calculadas`, `detalle_decisiones` | Se crean al primer insert. |

### 8.6. Variables de entorno principales

| Variable | Valor por defecto | Uso |
|---|---|---|
| `HW_SERVICE_TOKEN` | `""` | Token para los endpoints internos. **Obligatorio.** |
| `VIVIENDA_API_URL` | `http://harmoniwatts-vivienda-api:8082` | |
| `ELECTRODOMESTICOS_API_URL` | `http://harmoniwatts-electrodomesticos-api:8083` | |
| `TARIFF_SERVICE_URL` | `http://harmoniwatts-tariff-service:8006` | |
| `PREDICTION_SERVICE_URL` | `http://harmoniwatts-prediction-service:8000` | |
| `DATABASE_URL` o `POSTGRES_*` | `localhost:5432/harmoniwatts` | `DATABASE_URL` tiene prioridad. |
| `MONGO_URL`, `MONGO_DB` | `mongodb://mongo:27017`, `harmoniwatts` | |
| `RABBITMQ_URL`, `RABBITMQ_EXCHANGE` | `amqp://guest:guest@rabbitmq:5672/`, `harmoniwatts` | |
| `HORIZONTE_HORAS` | `48` | Horas de predicción pedidas. |
| `HORAS_DESPLAZABLES_DEFAULT` | `3` | Horas desplazables supuestas para los electrodomésticos desplazables. |
| `BALANCE_AHORRO_CONFORT_DEFAULT` | `50` | Balance ahorro/confort (0 = confort, 100 = ahorro). |
| `BATCH_HORA` | `5` | Hora del batch diario. |

---

## 9. Limitaciones conocidas

1. **Sin `/health`:** el servicio no tiene endpoints de salud ni de readiness.
2. **Oportunidades y plan sin filtro de fecha:** §3.1 y §7.1 usan las ventanas guardadas de todas las fechas, no solo las de hoy ni las del parámetro `fecha`. Además, §7.1 guarda una fila nueva en `plan_horario` en cada llamada, con `cod_comercializadora` vacío.
3. **`ahorro_estimado_eur` está en COP:** el nombre viene de la tabla `recomendacion` existente.
4. **`dias_semana` depende del sistema:** el día va en inglés (`"monday"`) y depende del *locale* del servidor.
5. **La simulación es limitada:** §6.5 solo valida que la hora esté entre 0 y 23 y devuelve el ahorro original de la recomendación, sin recalcularlo para la nueva hora. Si la recomendación no existe, responde `200` en lugar de `404`.
6. **Formatos de hora distintos:** las respuestas de las decisiones (§6.2–§6.4) devuelven `hora_ajustada` como `"HH:MM:SS"`, pero la lista de §7.2 la devuelve como `"HH:MM"`. Los períodos críticos (§4.1) devuelven las horas como enteros.
7. **Los períodos críticos sobran con precios planos:** si casi todas las horas tienen el mismo precio, el percentil 80 marca casi todo el día como crítico.
8. **Valores supuestos:** el balance ahorro/confort (50) y las horas desplazables (3) son fijos, porque ninguna API expone `PreferenciaConfort` ni las horas desplazables.
9. **Sin control de estado en las decisiones:** una recomendación ya decidida puede volver a decidirse; la nueva decisión reemplaza a la anterior.
10. **Contratos con `/`:** los servicios Spring rechazan por defecto `%2F` en la ruta, así que un contrato que contenga `/` no se puede resolver.
