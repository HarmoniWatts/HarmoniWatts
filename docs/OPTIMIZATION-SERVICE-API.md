# Contrato REST: `optimization-service`

Este documento es el contrato de la API del `optimization-service` de HarmoniWatts, **tal como está implementada hoy**. Cubre:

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
| Autenticación | Rutas `/viviendas/{id}/...`: `Authorization: Bearer` del usuario (se comprueba en `vivienda-api` que la vivienda sea suya). Todas las demás rutas: `X-Service-Token` (solo entre servicios; no se publican en el Ingress). Sin credencial válida responden `401`. |
| Identificación del cliente | Por vivienda en la ruta del usuario. En las demás, por contrato: `{no_contrato}/{cod_retail}`, donde `cod_retail` es el código de la comercializadora (`cod_comercializadora`). |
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

> El `prediction-service` es una excepción: ante cualquier fallo, el cálculo sigue usando solo los precios.

---

## 2. Resumen de endpoints

Todas las rutas llevan el prefijo `/api/v1/optimization`.

| Método | Ruta | Propósito | Llama a otros servicios |
|---|---|---|---|
| GET | `/viviendas/{id}/oportunidades` | Ranking de la vivienda del usuario, calculado en el momento (§3.0). | Sí |
| GET | `/viviendas/{id}/recomendaciones` | Recomendaciones guardadas de la vivienda, con su decisión (§6.7). | Sí (vivienda-api) |
| POST | `/viviendas/{id}/recomendaciones/{id_recomendacion}/aceptar` · `rechazar` · `ajustar` | Decisión del usuario (§6.7). | Sí (vivienda-api) |
| GET | `/viviendas/{id}/recomendaciones/{id_recomendacion}/simulacion` | Valida una hora alternativa (§6.7). | Sí (vivienda-api) |
| POST | `/viviendas/{id}/recomendaciones/lote/aceptar` | Acepta varias (§6.7). | Sí (vivienda-api) |
| GET | `/viviendas/{id}/decisiones` | Historial de decisiones de la vivienda (§6.7). | Sí (vivienda-api) |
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

## 3. Oportunidades

Una **ventana de oportunidad** es la hora a la que conviene mover un uso de un electrodoméstico optimizable para pagar menos.

### 3.0. `GET /viviendas/{id}/oportunidades` (frontend)

Se calcula en cada petición, así que refleja la tarifa, la predicción, los hábitos y los horarios de confort vigentes. Las únicas demoras son las cachés: 30 minutos para la tarifa y 10 para la predicción.

Cómo se calcula, por cada electrodoméstico activo y optimizable:

1. Se toma su perfil semanal de consumo (`electrodomesticos-api`, HAR-20) y se separa en usos seguidos. Por ejemplo, «lunes 19:00, 2 h».
2. Para cada uso se prueban las 24 horas de inicio del mismo día. Se descarta la hora si el ciclo completo toca un bloque de confort (HAR-4) o se encima con otro uso del mismo aparato.
3. Gana la hora de menor costo (kWh × precio). Entre horas de igual costo, la de menor demanda prevista del hogar; después, la más cercana a la habitual. La predicción nunca elige una hora más cara.
4. El ahorro mensual es el semanal × 30,4375 / 7. El ranking va de mayor a menor ahorro mensual.

Si el mes actual no tiene tarifa, se usa la del último publicado (`tarifa.vigente = false`). Si la predicción falla o viene vacía, se sigue solo con la tarifa (`prediccionUsada = false`). Si no se pueden leer los horarios de confort, responde `502`: no se recomienda sin conocerlos.

```json
{
  "idVivienda": 14,
  "generadoEn": "2026-12-15T12:47:58-05:00",
  "disponible": true,
  "motivo": null,
  "tarifa": { "mes": "2026-11", "vigente": false, "precioMin": 845.27, "precioMax": 864.14 },
  "prediccionUsada": true,
  "horariosConfort": 1,
  "ahorroMensualCop": 82.87,
  "oportunidades": [
    {
      "posicion": 1, "idElectro": 8, "nombre": "Lavadora", "tipoCodigo": "LAVADORA",
      "ahorroMensualCop": 82.87, "ahorroPct": 0.98, "costoMensualCop": 8454.3,
      "proxima": {
        "inicio": "2026-12-17T07:00:00-05:00", "duracionHoras": 2, "kwh": 0.75,
        "horaActual": "18:00", "horaInicio": "07:00", "horaFin": "09:00",
        "costoActualCop": 648.11, "costoCop": 641.75, "ahorroCop": 6.35
      },
      "ventanas": [
        { "dias": [2, 4, 6], "horaActual": "18:00", "horaInicio": "07:00", "horaFin": "09:00", "duracionHoras": 2, "ahorroUsoCop": 6.35 }
      ]
    }
  ],
  "descartados": [{ "idElectro": 13, "nombre": "Calentador", "tipoCodigo": "TERMO_ELECTRICO", "motivo": "CONFORT" }]
}
```

| `descartados[].motivo` | Significado |
|---|---|
| `SIN_HORARIO` | No tiene franjas de uso registradas. |
| `CONFORT` | Hay horas más baratas, pero todas tocan un horario de confort. |
| `MEJOR_HORA` | Ya se usa a la hora más barata, o el ahorro es menor de 1 COP al mes. |
| `USO_CONTINUO` | Funciona 24 horas seguidas o más. |
| `NO_OPTIMIZABLE` | El usuario no lo marcó como optimizable. |

Con `disponible = false`, `motivo` es `SIN_UBICACION` (la vivienda no tiene ciudad) o `SIN_TARIFA`.

| HTTP | Cuándo |
|---|---|
| `401` | Falta el token o no es válido. |
| `404` | La vivienda no existe o es de otro usuario. |
| `502` | Falla `vivienda-api`, `electrodomesticos-api` o `tariff-service`. |

### 3.1. `GET /oportunidades/{no_contrato}/{cod_retail}`

Ranking guardado por el cálculo de hoy (§8.4), por `posicion`. Admite `id_electro` y `limite`. Cada elemento trae `id_ventana`, `posicion`, `id_electro`, `nombre_electro`, `hora_actual`, `hora_inicio`, `hora_fin`, `dias_semana` (1 = lunes), `ahorro_cop` (próximo uso), `ahorro_mensual_cop` y `ahorro_pct`.

### 3.2. `POST /oportunidades/{no_contrato}/{cod_retail}/recalcular`

Repite el cálculo diario del contrato: reemplaza sus ventanas de hoy y las recomendaciones `pendiente`. Un electrodoméstico cuya recomendación de hoy ya se aceptó o rechazó no vuelve a proponerse.

```json
{ "no_contrato": "C-1", "cod_retail": "ENERTOTAL", "ventanas": 3, "recomendaciones": 2 }
```

| HTTP | Cuándo |
|---|---|
| `404` | Ninguna vivienda con ubicación tarifaria tiene ese contrato. |
| `502` | Falla un servicio externo. |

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

### 6.7. Rutas del usuario (`/viviendas/{id}/...`)

Las mismas operaciones de §6 y §7.2, pero autenticadas con el JWT del usuario y referidas a su vivienda. Las usan el frontend e `insights-service` (`POST /api/v1/recommendations/{id}/apply|dismiss`). Las recomendaciones se generan por vivienda en el cálculo diario, también para viviendas sin contrato (`no_contrato` nulo).

| Método | Ruta | Parámetros |
|---|---|---|
| GET | `/viviendas/{id}/recomendaciones` | `fecha` (opcional, hoy por defecto), `estado` (`pendiente` \| `aplicada` \| `descartada`) |
| POST | `/viviendas/{id}/recomendaciones/{id_recomendacion}/aceptar` | — |
| POST | `/viviendas/{id}/recomendaciones/{id_recomendacion}/rechazar` | `motivo` (query, máx. 255) |
| POST | `/viviendas/{id}/recomendaciones/{id_recomendacion}/ajustar` | `hora` (query, `HH:MM`) |
| GET | `/viviendas/{id}/recomendaciones/{id_recomendacion}/simulacion` | `hora` (query, `HH:MM`) |
| POST | `/viviendas/{id}/recomendaciones/lote/aceptar` | body: lista de ids (1–50) |
| GET | `/viviendas/{id}/decisiones` | — |

Cada recomendación de `GET /viviendas/{id}/recomendaciones` trae, además de los campos de §6.1: `inicio` (fecha-hora ISO con zona, p. ej. `"2026-12-14T23:00:00-05:00"`), `nombre_electro`, `hora_actual`, `ahorro_mensual_cop`, `ahorro_pct` y `decision` (`{ decision, fecha_decision, hora_ajustada, motivo_rechazo }` o `null`).

| HTTP | Cuándo |
|---|---|
| `401` | Falta el token o no es válido. |
| `404` | La vivienda no es del usuario, o la recomendación es de otra vivienda. |
| `422` | Hora con formato inválido, `estado` desconocido o lote vacío / de más de 50. |

Los eventos `recomendacion.aceptada|rechazada|ajustada` incluyen `id_vivienda` además del contrato.

CORS: el servicio acepta `GET` y `POST` con las cabeceras `Authorization` y `Content-Type`.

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
| `vivienda-api` | `GET /api/v1/viviendas` y `/{id}/confort` | Token del usuario | `502` |
| `electrodomesticos-api` | `GET /api/v1/viviendas/{id}/electrodomesticos/estimacion` | Token del usuario | `502` |
| `tariff-service` | `GET /api/v1/tariff/ubicacion/tarifa` y `/calendario` | Ninguna | `502` |
| `vivienda-api` | `GET /api/v1/internal/viviendas` (cálculo diario) | `X-Service-Token` | Se reintenta al arrancar |
| `electrodomesticos-api` | `GET /api/v1/internal/viviendas/{id}/electrodomesticos/estimacion` (cálculo diario) | `X-Service-Token` | Se omite esa vivienda |
| `vivienda-api` | `GET /api/v1/internal/contratos/{noContrato}/{codComercializadora}` | `X-Service-Token` | `404` → `404`; otro error → `502` |
| `electrodomesticos-api` | `GET /api/v1/internal/contratos/{noContrato}/{codComercializadora}/electrodomesticos` | `X-Service-Token` | `404` → `404`; otro error → `502` |
| `tariff-service` | `GET /api/v1/tariff/active/daily-bands/contrato/{no_contrato}/{cod_comercializadora}?fecha=&consumo_mensual_kwh=` | Ninguna | `502` |
| `prediction-service` | `GET /api/v1/prediction/contrato/{no_contrato}/{cod_retail}?horizonte=48&persistir=false` | Ninguna | Sigue sin predicción |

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

### 8.4. Cálculo diario

Todos los días a las `BATCH_HORA`:00 (05:00, `America/Bogota`) se calculan todas las viviendas con ciudad y estrato (`GET /api/v1/internal/viviendas`). Si una falla, las demás siguen.

Al arrancar, si hoy no hay nada calculado, el cálculo se hace en ese momento, con reintentos cada minuto. Cubre los días en que el servidor estaba apagado a las 05:00.

### 8.5. Persistencia

Todas las tablas las crea [`sql/migrate-optimization.sql`](../sql/migrate-optimization.sql), que el despliegue aplica solo. El histórico de cálculos va a la colección `ventanas_calculadas` de MongoDB; si MongoDB falla, el cálculo se guarda igual en PostgreSQL.

### 8.6. Variables de entorno principales

| Variable | Valor por defecto | Uso |
|---|---|---|
| `HW_SERVICE_TOKEN` | `""` | Token para los endpoints internos. **Obligatorio.** |
| `VIVIENDA_API_URL` | `http://harmoniwatts-vivienda-api:8082` | |
| `ELECTRODOMESTICOS_API_URL` | `http://harmoniwatts-electrodomesticos-api:8083` | |
| `TARIFF_SERVICE_URL` | `http://harmoniwatts-tariff-service:8006` | |
| `PREDICTION_SERVICE_URL` | `http://harmoniwatts-prediction-service:8000` | |
| `DATABASE_URL` o `POSTGRES_*` | `localhost:5432/harmoniwatts` | `DATABASE_URL` tiene prioridad. |
| `MONGO_URL`, `MONGO_DB` | `mongodb://harmoniwatts-mongodb:27017`, `harmoniwatts` | |
| `RABBITMQ_URL`, `RABBITMQ_EXCHANGE` | `""` (sin eventos), `harmoniwatts` | |
| `HORIZONTE_HORAS` | `48` | Horas de predicción pedidas. |
| `HORAS_DESPLAZABLES_DEFAULT` | `3` | Horas desplazables supuestas para los electrodomésticos desplazables. |
| `BATCH_HORA` | `5` | Hora del batch diario. |
| `CORS_ORIGINS` | `http://localhost:4200` | Orígenes permitidos, separados por coma. |

---

## 9. Limitaciones conocidas

1. **`ahorro_estimado_eur` está en COP:** el nombre viene de la tabla `recomendacion` existente.
2. **La simulación es limitada:** §6.5 solo valida que la hora esté entre 0 y 23 y devuelve el ahorro original de la recomendación.
3. **Los períodos críticos dependen del mes actual:** §4.1 responde `502` mientras la tarifa del mes no esté publicada, y con precios casi planos marca demasiadas horas.
4. **Horas desplazables supuestas:** §5.1 devuelve 3 para todos los optimizables.
5. **Sin control de estado en las decisiones:** una recomendación ya decidida puede volver a decidirse.
6. **Predicción con huecos:** el modelo omite los medidores con más de 6 horas seguidas sin lecturas en las últimas 3 semanas. En ese caso `prediccionUsada` es `false`.
