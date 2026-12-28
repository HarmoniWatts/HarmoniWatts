# Contrato REST: `optimization-service`

Este documento es el contrato de la API del `optimization-service` de HarmoniWatts, **tal como está implementada hoy**. Cubre:

- las ventanas de oportunidad (mejor hora para usar cada electrodoméstico desplazable);
- los períodos críticos de precio del día;
- la clasificación de cargas (fijas u optimizables);
- las recomendaciones y las decisiones del usuario (aceptar, rechazar, ajustar);
- el plan horario;
- los procesos en segundo plano: el batch diario y los eventos de RabbitMQ.

Swagger está disponible en `/docs` y el esquema OpenAPI generado por FastAPI en `/openapi.json`. La colección de Postman está en [`postman/HarmoniWatts optimization-service.postman_collection.json`](../backend/optimization-service/postman/HarmoniWatts%20optimization-service.postman_collection.json) (ver §1.1).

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

### 1.1. Colección de Postman

La colección cubre todos los endpoints de §2 y se organiza por tipo de autenticación:

| Carpeta | Rutas | Autenticación |
|---|---|---|
| Rutas del usuario | `/viviendas/{{idVivienda}}/...` (las 9 de §3.0, §6.7 y §7.3) | `Authorization: Bearer {{userToken}}`, definida en la carpeta. |
| Oportunidades, Períodos críticos, Cargas flexibles, Recomendaciones, Plan horario, Decisiones | `/{recurso}/{{noContrato}}/{{codRetail}}/...` | `X-Service-Token: {{serviceToken}}`, definida en la colección y heredada por estas carpetas. |

Variables de la colección:

| Variable | Valor inicial | Uso |
|---|---|---|
| `baseUrl` | `http://localhost:8008/api/v1/optimization` | Base URL con el prefijo. |
| `serviceToken` | vacío | Valor de `HW_SERVICE_TOKEN` del servicio. Sin él, las rutas por contrato responden `401`. |
| `userToken` | vacío | JWT del usuario emitido por Keycloak, sin el prefijo `Bearer`. |
| `idVivienda` | `1` | Vivienda del usuario del token; si es de otro usuario, `404`. |
| `noContrato`, `codRetail` | `73894`, `ENERTOTAL` | Contrato de las rutas entre servicios. |
| `idRecomendacion` | `1` | Recomendación para aceptar, rechazar, ajustar o simular. |
| `hora` | `02:00` | `HH:MM` para `ajustar` y `simulacion`. |
| `fecha` | `2026-12-14` | `YYYY-MM-DD` para el plan horario y el filtro de recomendaciones. |
| `desde`, `hasta` | vacíos | Período del ahorro acumulado (§7.3). |
| `idElectro` | vacío | Filtro opcional del ranking por contrato. |

Los parámetros opcionales (`id_electro` en el ranking por contrato, `fecha` y `estado` en recomendaciones, `motivo` en rechazar, `desde` y `hasta` en ahorro) vienen desactivados en cada petición: se activan en la pestaña *Params* cuando se necesitan.

---

## 2. Resumen de endpoints

Todas las rutas llevan el prefijo `/api/v1/optimization`.

| Método | Ruta | Propósito | Llama a otros servicios |
|---|---|---|---|
| GET | `/viviendas/{id}/oportunidades` | Ranking de la vivienda del usuario, calculado en el momento (§3.0). | Sí |
| GET | `/viviendas/{id}/recomendaciones` | Recomendaciones guardadas de la vivienda, con su decisión (§6.7). | Sí (vivienda-api) |
| POST | `/viviendas/{id}/recomendaciones/{id_recomendacion}/aceptar` · `rechazar` · `ajustar` | Decisión del usuario (§6.7). | Sí (vivienda-api) |
| GET | `/viviendas/{id}/recomendaciones/{id_recomendacion}/simulacion` | Costo y ahorro a otra hora (§6.5). | Sí |
| POST | `/viviendas/{id}/recomendaciones/lote/aceptar` | Acepta varias (§6.7). | Sí (vivienda-api) |
| GET | `/viviendas/{id}/decisiones` | Historial de decisiones de la vivienda (§6.7). | Sí (vivienda-api) |
| GET | `/viviendas/{id}/ahorro` | Ahorro acumulado de la vivienda (§7.3). | Sí (vivienda-api) |
| GET · PUT | `/viviendas/{id}/preferencia` | Balance ahorro/confort de la vivienda; el PUT recalcula las recomendaciones de hoy (§6.8). | Sí (vivienda-api, electrodomesticos-api, tariff-service) |
| GET | `/viviendas/{id}/periodos-criticos` | Franjas caras de hoy de la vivienda del usuario (§4.2). | Sí (vivienda-api, tariff-service) |
| GET | `/oportunidades/{no_contrato}/{cod_retail}` | Ranking de ventanas de oportunidad guardadas. | No |
| POST | `/oportunidades/{no_contrato}/{cod_retail}/recalcular` | Recalcula ventanas y recomendaciones del contrato. | Sí |
| GET | `/periodos-criticos/{no_contrato}/{cod_retail}` | Franjas de precio crítico de hoy. | Sí |
| GET | `/cargas-flexibles/{no_contrato}/{cod_retail}` | Electrodomésticos y su clasificación. | Sí |
| GET | `/recomendaciones/{no_contrato}/{cod_retail}` | Recomendaciones del contrato. | No |
| POST | `/recomendaciones/{no_contrato}/{cod_retail}/{id_recomendacion}/aceptar` | Acepta una recomendación. | No |
| POST | `/recomendaciones/{no_contrato}/{cod_retail}/{id_recomendacion}/rechazar` | Rechaza una recomendación. | No |
| POST | `/recomendaciones/{no_contrato}/{cod_retail}/{id_recomendacion}/ajustar` | Acepta una recomendación con otra hora. | Sí |
| GET | `/recomendaciones/{no_contrato}/{cod_retail}/{id_recomendacion}/simulacion` | Costo y ahorro a otra hora (§6.5). | Sí |
| POST | `/recomendaciones/{no_contrato}/{cod_retail}/lote/aceptar` | Acepta varias recomendaciones. | No |
| GET | `/plan/{no_contrato}/{cod_retail}` | Plan horario del contrato para una fecha. | No |
| GET | `/decisiones/{no_contrato}/{cod_retail}` | Historial de decisiones del contrato. | No |
| GET | `/decisiones/{no_contrato}/{cod_retail}/ahorro` | Ahorro acumulado del contrato (§7.3). | No |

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
  "tarifa": { "mes": "2026-11", "vigente": false, "estimada": false, "precioMin": 845.27, "precioMax": 864.14 },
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

`tarifa.estimada` es `true` cuando la comercializadora aún no publica el mes y tariff-service devuelve una estimación. Esa tarifa se guarda en caché solo 5 minutos (la publicada, 30), para que la publicada la reemplace en cuanto se sincroniza.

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

Una hora es crítica si su precio está en el 20 % más caro del día (percentil 80 de las horas que tienen precio) **y** por encima del promedio del día. La segunda condición evita que, en tarifas por franjas (valle, media, punta) con muchos precios repetidos, la franja media quede marcada como crítica, y que una tarifa plana tenga horas críticas. Las horas críticas consecutivas se agrupan en una sola franja.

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

### 4.2. `GET /viviendas/{id}/periodos-criticos` (frontend, HAR-30)

Lo mismo para la vivienda del usuario, con su JWT y la tarifa de la ubicación de la vivienda (zona, mercado y estrato), como el ranking de §3.0. Si el mes no está publicado se usa el último publicado.

**Respuesta `200`**:

```json
{
  "idVivienda": 14,
  "fecha": "2026-12-27",
  "disponible": true,
  "motivo": null,
  "tarifa": { "mes": "2026-12", "vigente": true, "estimada": false, "precioMin": 500.0, "precioMax": 1000.0, "precioPromedio": 708.33 },
  "precios": [500.0, 500.0, "… 24 valores, uno por hora"],
  "periodos": [
    { "horaInicio": "18:00", "horaFin": "22:00", "horas": 4, "precioPromedio": 1000.0, "sobrePromedioPct": 41.2 }
  ]
}
```

`disponible = false` con `motivo` `SIN_UBICACION` (la vivienda no tiene ciudad o estrato) o `SIN_TARIFA` (no hay tarifa publicada). `401` sin token y `404` si la vivienda no es del usuario.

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

Antes de guardar se simula la hora (§6.5). Si cae en un bloque de confort o se cruza con otro uso del mismo electrodoméstico, **no se acepta** (`422`). Si la simulación pudo calcular el costo, la decisión guarda:

- `valor_ajustado_ahorro`: ahorro real por uso a esa hora (`ahorro_uso_cop`), en COP. Puede ser negativo si la hora es más cara que la habitual. Es el valor que suma el ahorro acumulado (§7.3).
- `restricciones_aplicadas`: los avisos de la simulación (p. ej. `["SIN_AHORRO"]`).
- `modelo_usado`: `"simulacion-tarifa"`.

Si no se pudo calcular (`calculada = false`), la hora se acepta sin `valor_ajustado_ahorro`.

**Respuesta `200`**: la decisión, con el mismo formato que en §6.2, `"decision": "ajustar"` y `"hora_ajustada": "02:00:00"` (con segundos).

| HTTP | Cuándo |
|---|---|
| `404` | Igual que en §6.2. |
| `422` | Falta `hora`, no tiene formato `HH:MM` (`"Hora inválida: '25:00'. Formato esperado HH:MM"`), o no se puede elegir: `"No se puede ajustar a las 21:00: cae en tu horario de confort (lunes)"`. |
| `502` | Falla `vivienda-api`, `electrodomesticos-api` o `tariff-service` al simular. |

### 6.5. `GET .../{id_recomendacion}/simulacion`

Calcula qué pasaría si el uso empezara a otra hora (HAR-36), con los mismos datos y reglas que el ranking:

- el perfil semanal del electrodoméstico, de `electrodomesticos-api`;
- la tarifa de la ubicación de la vivienda, de `tariff-service`;
- los bloques de confort, de `vivienda-api`.

Se costea el uso que empieza a la hora habitual (`hora_actual` de la ventana), en cada día de la semana que lo tiene, movido a `hora` el mismo día. No guarda nada.

En la ruta del usuario los datos se piden con su token; en la ruta por contrato, con los endpoints internos (`X-Service-Token`).

| Parámetro | Dónde | Tipo | Obligatorio | Descripción |
|---|---|---|---|---|
| `hora` | query | string | sí | Hora a simular, `HH:MM`. La tarifa es horaria: se costea desde la hora en punto (`21:30` cuenta como `21:00`). |

**Respuesta `200`**:

```json
{
  "id_recomendacion": 15,
  "hora": "04:00",
  "hora_sugerida": "23:00",
  "hora_actual": "19:00",
  "calculada": true,
  "valida": true,
  "restricciones_aplicadas": [],
  "dias": [1, 2],
  "dias_en_confort": [],
  "dias_con_otro_uso": [],
  "duracion_horas": 1,
  "kwh_uso": 1.0,
  "tarifa_mes": "2026-12",
  "costo_actual_cop": 1000.0,
  "costo_sugerido_cop": 500.0,
  "costo_simulado_cop": 700.0,
  "ahorro_uso_cop": 300.0,
  "ahorro_mensual_cop": 2608.93,
  "diferencia_vs_sugerida_cop": 200.0,
  "ahorro_estimado_eur": 300.0
}
```

| Campo | Descripción |
|---|---|
| `dias` | Días (1 = lunes … 7 = domingo) con ese uso a la hora habitual. |
| `costo_*_cop` | Costo promedio de un uso a la hora habitual, a la sugerida y a la simulada. |
| `ahorro_uso_cop` | `costo_actual_cop − costo_simulado_cop`. Negativo si la hora es más cara que la habitual. |
| `ahorro_mensual_cop` | `ahorro_uso_cop × len(dias) × 30.4375 / 7`. |
| `diferencia_vs_sugerida_cop` | `costo_simulado_cop − costo_sugerido_cop`. Mayor que 0: la hora elegida es más cara que la sugerida. |
| `ahorro_estimado_eur` | Igual a `ahorro_uso_cop`; se mantiene por compatibilidad. |
| `valida` | `false` si hay alguna restricción bloqueante. |
| `calculada` | `false` si no se pudo costear: entonces solo vienen `hora`, `hora_sugerida`, `hora_actual`, `valida` y `restricciones_aplicadas`. |

`restricciones_aplicadas`:

| Código | Bloquea | Cuándo |
|---|---|---|
| `CONFORT` | Sí | Alguna hora del ciclo cae en un bloque de confort (`dias_en_confort`). |
| `SOLAPA_USO` | Sí | Se cruza con otro uso del mismo electrodoméstico (`dias_con_otro_uso`). |
| `SIN_AHORRO` | No | La hora no es más barata que la habitual. |
| `SIN_USO` | No | No hay ventana guardada para la recomendación, o el horario del aparato cambió desde el cálculo. `calculada = false`. |
| `SIN_UBICACION` / `SIN_TARIFA` | No | La vivienda no tiene ubicación tarifaria o no hay tarifa. `calculada = false`. |

| HTTP | Cuándo |
|---|---|
| `404` | La recomendación no existe o es de otra vivienda / contrato. |
| `422` | `hora` sin formato `HH:MM`. |
| `502` | Falla un servicio externo. |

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
| GET | `/viviendas/{id}/oportunidades` | — (ver §3.0) |
| GET | `/viviendas/{id}/recomendaciones` | `fecha` (opcional, hoy por defecto), `estado` (`pendiente` \| `aplicada` \| `descartada`) |
| POST | `/viviendas/{id}/recomendaciones/{id_recomendacion}/aceptar` | — |
| POST | `/viviendas/{id}/recomendaciones/{id_recomendacion}/rechazar` | `motivo` (query, máx. 255) |
| POST | `/viviendas/{id}/recomendaciones/{id_recomendacion}/ajustar` | `hora` (query, `HH:MM`) |
| GET | `/viviendas/{id}/recomendaciones/{id_recomendacion}/simulacion` | `hora` (query, `HH:MM`) |
| POST | `/viviendas/{id}/recomendaciones/lote/aceptar` | body: lista de ids (1–50) |
| GET | `/viviendas/{id}/decisiones` | — |
| GET | `/viviendas/{id}/ahorro` | `desde`, `hasta` (opcionales, ver §7.3) |

Cada recomendación de `GET /viviendas/{id}/recomendaciones` trae, además de los campos de §6.1: `inicio` (fecha-hora ISO con zona, p. ej. `"2026-12-14T23:00:00-05:00"`), `nombre_electro`, `hora_actual`, `ahorro_mensual_cop`, `ahorro_pct` y `decision` (`{ decision, fecha_decision, hora_ajustada, motivo_rechazo }` o `null`).

| HTTP | Cuándo |
|---|---|
| `401` | Falta el token o no es válido. |
| `404` | La vivienda no es del usuario, o la recomendación es de otra vivienda. |
| `422` | Hora con formato inválido, `estado` desconocido o lote vacío / de más de 50. |

Los eventos `recomendacion.aceptada|rechazada|ajustada` incluyen `id_vivienda` además del contrato.

CORS: el servicio acepta `GET` y `POST` con las cabeceras `Authorization` y `Content-Type`.

---

### 6.8. Balance ahorro/confort (HAR-40)

`GET /viviendas/{id}/preferencia` y `PUT /viviendas/{id}/preferencia` con el JWT del usuario. El valor se guarda en `preferenciaconfort.balance_ahorro_confort` (1 = máximo confort, 100 = máximo ahorro; por defecto 50).

El motor de ventanas lo usa en cada uso de un electrodoméstico:

| Balance | Desplazamiento máximo desde la hora habitual | Aprovechamiento mínimo de la diferencia de precio del día |
|---|---|---|
| 1 (máximo confort) | 2 h | 50 % |
| 50 (por defecto) | 12 h | 25,3 % |
| 100 (máximo ahorro) | todo el día (23 h) | cualquiera |

Entre esos puntos se interpola de forma lineal. El aprovechamiento compara el ahorro del cambio con `kWh del uso × (precio máximo − precio mínimo del día)`. Es relativo a la tarifa a propósito: en Cali los precios del día varían ~2 % ($843–$861/kWh) y un mínimo en % del costo del uso dejaba sin recomendaciones a casi cualquier balance. Si el balance impide mover un uso que sí tenía una hora más barata, el electrodoméstico aparece en `descartados` con el motivo `PREFERENCIA`. El ranking de §3.0 incluye el campo `balance` con los valores aplicados.

**`PUT` cuerpo**: `{ "balance": 75 }` (entero de 1 a 100; si no, `422`).

**Respuesta `200`** (GET y PUT):

```json
{
  "idVivienda": 14,
  "elegido": true,
  "balance": { "valor": 75, "desplazamientoMaxHoras": 18, "aprovechamientoMinimoPct": 12.6 },
  "recalculado": true,
  "recomendaciones": 3
}
```

`recalculado` y `recomendaciones` solo vienen en el `PUT`: al guardar se recalculan las ventanas de hoy y se reemplazan las recomendaciones **pendientes** del día; las aceptadas, ajustadas o rechazadas se conservan. Si el recálculo falla, la preferencia queda guardada (`recalculado: false`) y la aplica el cálculo diario.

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

`decision` toma los valores `aceptar`, `rechazar` o `ajustar`. Cada decisión incluye también `valor_ajustado_ahorro` (COP por uso, solo en ajustes simulados) y `restricciones_aplicadas`.

### 7.3. Ahorro acumulado (HAR-18)

- Usuario: `GET /viviendas/{id}/ahorro` (JWT).
- Entre servicios: `GET /decisiones/{no_contrato}/{cod_retail}/ahorro` (`X-Service-Token`).

Suma el ahorro de las recomendaciones **aceptadas o ajustadas** cuya `fecha_propuesta` está en el rango. Cada una es un uso movido desde la hora habitual:

- aceptada: el ahorro por uso de la recomendación (`ahorro_estimado_eur`);
- ajustada: el ahorro simulado a la hora elegida (`valor_ajustado_ahorro`), o el de la recomendación si no se pudo simular.

Es una **estimación** frente a la hora habitual declarada con la tarifa de la vivienda, no una medición del medidor.

| Parámetro | Dónde | Tipo | Obligatorio | Descripción |
|---|---|---|---|---|
| `desde` | query | date | no | Por defecto, sin límite inferior. |
| `hasta` | query | date | no | Por defecto, hoy. |

**Respuesta `200`**:

```json
{
  "desde": "2026-12-01",
  "hasta": "2026-12-31",
  "ahorro_total_cop": 920.5,
  "kwh_desplazados": 2.0,
  "usos_optimizados": 2,
  "decisiones": { "aceptadas": 1, "ajustadas": 1, "rechazadas": 0 },
  "por_mes": [{ "mes": "2026-12", "ahorro_cop": 920.5, "usos": 2 }],
  "por_electro": [
    { "id_electro": 2, "nombre_electro": "Lavadora", "ahorro_cop": 800.0, "usos": 1 },
    { "id_electro": 1, "nombre_electro": "Calentador", "ahorro_cop": 120.5, "usos": 1 }
  ],
  "base_comparacion": "hora_habitual"
}
```

`insights-service` lo usa en `GET /api/v1/dashboard/summary?idVivienda=`: `savingsAccumulatedCop` pasa a ser el ahorro del mes (`savingsSource = "recomendaciones"`). Sin `idVivienda`, o si este servicio falla, mantiene la estimación por tarifa (`savingsSource = "estimacion_tarifa"`).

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
2. **Simulación y ahorro por hora en punto:** la tarifa es horaria, así que §6.5 costea desde la hora en punto. El ahorro acumulado (§7.3) es una estimación frente a la hora habitual, no una medición.
3. **Los períodos críticos dependen del mes actual:** §4.1 responde `502` mientras la tarifa del mes no esté publicada, y con precios casi planos marca demasiadas horas.
4. **Horas desplazables supuestas:** §5.1 devuelve 3 para todos los optimizables.
5. **Sin control de estado en las decisiones:** una recomendación ya decidida puede volver a decidirse.
6. **Predicción con huecos:** el modelo omite los medidores con más de 6 horas seguidas sin lecturas en las últimas 3 semanas. En ese caso `prediccionUsada` es `false`.
