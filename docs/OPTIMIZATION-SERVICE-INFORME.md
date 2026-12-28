# Informe técnico: construcción y lógica del `optimization-service`

**Proyecto:** HarmoniWatts, sistema de gestión de energía para el hogar (HEMS)
**Historia principal:** HAR-29, *Detección de ventanas de oportunidad*
**Historias relacionadas:** HAR-30, HAR-33, HAR-34, HAR-35, HAR-36, HAR-37, HAR-40 y HAR-41
**Rama:** `feature/HAR-29-optimization-service`
**Documentos relacionados:**
- Contrato de la API: [OPTIMIZATION-SERVICE-API.md](OPTIMIZATION-SERVICE-API.md)
- Alcance funcional: [Responsabilidades de optimization-service](../backend/optimization-service/Responsabilidades%20de%20optimization-service%20(versión%20ampliada).md)

---

## 1. Propósito

En Colombia el precio de la energía puede variar según la hora del día y la comercializadora. Un hogar que usa sus electrodomésticos siempre a la misma hora paga más de lo necesario cuando esa hora coincide con un precio alto.

El `optimization-service` es el componente de HarmoniWatts que **decide cuándo conviene consumir**. Para cada electrodoméstico que se puede mover de horario busca la hora más barata del día, estima cuánto se ahorraría y qué impacto tendría en el confort, y propone ese cambio como una **recomendación**. El usuario la acepta, la rechaza o la ajusta. Cada decisión queda registrada para que el sistema pueda aprender de las preferencias del usuario.

El servicio **no es dueño de datos maestros**: no guarda clientes, viviendas, electrodomésticos ni tarifas. Los lee de los servicios responsables y produce datos analíticos propios: ventanas, recomendaciones, decisiones y planes.

---

## 2. Tecnologías

| Componente | Tecnología | Uso |
|---|---|---|
| Framework web | FastAPI 0.128 + Uvicorn | API REST, validación de parámetros y documentación OpenAPI automática (`/docs`). |
| Configuración | pydantic-settings 2.12 | Variables de entorno tipadas, con valores por defecto y lectura de `.env`. |
| Base relacional | PostgreSQL + SQLAlchemy 2.0 (driver psycopg 3) | Estado vigente: ventanas del día, recomendaciones y decisiones. |
| Base documental | MongoDB + Motor 3.6 (asíncrono) | Histórico completo de cálculos y detalle de las decisiones. |
| Cliente HTTP | httpx 0.28 (asíncrono) | Llamadas a los otros microservicios. |
| Mensajería | RabbitMQ + aio-pika 9.5 | Recibe eventos que obligan a recalcular y publica las decisiones del usuario. |
| Planificador | APScheduler 3.11 | Batch diario. |
| Contenedor | Docker (`python:3.14-slim`) | Expone el puerto `8008`. |

---

## 3. Construcción del servicio

### 3.1. Estructura por capas

El código sigue una arquitectura en capas. Cada capa depende solo de las capas inferiores, y FastAPI inyecta las dependencias (`app/api/deps.py`).

```
optimization-service/
├── app/
│   ├── main.py                  # Arranque: routers, manejadores de error, tablas, batch y consumidor
│   ├── config.py                # Configuración por variables de entorno
│   ├── api/
│   │   ├── deps.py              # Inyección de dependencias (servicios, repositorios, clientes)
│   │   └── routers/             # Capa HTTP: un router por recurso
│   │       ├── oportunidades.py, periodos_criticos.py, cargas_flexibles.py
│   │       └── recomendaciones.py, plan.py, decisiones.py
│   ├── services/                # Lógica de negocio
│   │   ├── ventanas_service.py          # Algoritmo de ventanas de oportunidad
│   │   ├── recomendaciones_service.py   # Ventanas → recomendaciones priorizadas
│   │   ├── decisiones_service.py        # Aceptar / rechazar / ajustar
│   │   ├── periodos_service.py          # Períodos críticos de precio
│   │   ├── cargas_service.py            # Clasificación fijo / optimizable
│   │   └── plan_service.py              # Plan horario
│   ├── clients/                 # Integración con otros microservicios
│   │   ├── user_client.py       # vivienda-api + electrodomesticos-api (por contrato)
│   │   ├── tariff_client.py     # tariff-service
│   │   └── prediction_client.py # prediction-service
│   ├── repositories/            # Acceso a datos
│   │   ├── db.py                # Motor y sesión de PostgreSQL
│   │   ├── optimization_repo.py # Consultas y transacciones en PostgreSQL
│   │   └── mongo_repo.py        # Escrituras en MongoDB
│   ├── domain/models.py         # Modelos ORM (tablas)
│   ├── events/                  # consumer.py (entrada) y publisher.py (salida) de RabbitMQ
│   ├── tasks/                   # recalculo.py (recálculo por contrato) y batch_diario.py
│   └── core/exceptions.py       # Errores de dominio → códigos HTTP
├── migrations/001_recomendacion_contrato.sql
└── postman/                     # Colección de pruebas
```

| Capa | Responsabilidad | No hace |
|---|---|---|
| Routers | Recibir la petición, validar parámetros y delegar. | No contiene lógica de negocio. |
| Servicios | Algoritmos y reglas de negocio. | No conocen HTTP ni SQL. |
| Clientes | Traducir las respuestas de otros servicios al formato interno. | No deciden nada. |
| Repositorios | Consultas, transacciones y persistencia. | No calculan nada. |

Esta separación permite probar los algoritmos con datos simulados, sin bases de datos ni otros servicios encendidos, que es como se validó el servicio (§8).

### 3.2. Etapas del desarrollo

1. **Andamiaje.** Se creó la estructura de carpetas y archivos de §3.1 a partir del diseño de responsabilidades.
2. **Revisión del código inicial.** Se encontraron 25 problemas: 11 críticos, 3 de flujo incompleto, 5 de lógica y 6 de recursos, configuración y seguridad. Los críticos impedían que el servicio funcionara:
   - errores de importación y firmas de métodos que no coincidían;
   - estados de recomendación que violaban los `CHECK` de la base de datos (`pendiente`, `aplicada`, `descartada`);
   - columnas que no existían en la tabla `recomendacion`;
   - rutas mal ordenadas: `/lote/aceptar` se interpretaba como un `id_recomendacion`;
   - eventos publicados en un exchange equivocado, con lo que se perdían;
   - una sesión de base de datos que quedaba inválida tras un error, por falta de *rollback*.
3. **Corrección de los críticos.** Se ajustaron los modelos al esquema real, se agregaron transacciones atómicas y *upserts*, y se ordenaron las rutas.
4. **Integración por contrato.** El flujo estaba incompleto: no había forma de obtener el contexto de un contrato sin el token de un usuario conectado, así que el batch y los eventos no podían funcionar. Se resolvió con endpoints internos en los otros servicios (§6).
5. **Cierre del flujo.** Se implementaron el recálculo por contrato, el batch diario, el consumidor de eventos y el endpoint de recálculo bajo demanda.
6. **Migración de base de datos** (`001_recomendacion_contrato.sql`). Se agregaron `no_contrato` y `cod_comercializadora` a `recomendacion`, se amplió `ahorro_estimado_eur` a `DECIMAL(12,2)` para guardar valores en COP y se rehízo la vista `v_recomendaciones_pendientes`.
7. **Validación** con pruebas de humo (§8).
8. **Documentación:** contrato de la API, colección de Postman, actualización de los contratos de los otros servicios y comentarios en Jira.

---

## 4. Modelo de datos

### 4.1. Clave de negocio

Todas las tablas del servicio identifican al cliente por **`no_contrato` + `cod_comercializadora`**, la misma clave que usan el `tariff-service`, el `prediction-service` y los registros de `cliente` y `vivienda`. Se eligió en lugar del identificador del usuario de Keycloak porque:

- el batch y los eventos se ejecutan **sin un usuario conectado**;
- `id_usuario` e `id_cliente` no son equivalentes al usuario de Keycloak;
- es la única clave común a todos los servicios.

### 4.2. Tablas en PostgreSQL

| Tabla | Creada por | Contenido |
|---|---|---|
| `ventana_oportunidad` | El servicio (`create_all`) | Ventanas calculadas: horas, costos, ahorro, confort y puntuación. Se reemplazan las del día en cada recálculo. |
| `periodo_critico` | El servicio | Definida para guardar los períodos críticos (hoy se calculan sin guardarse). |
| `clasificacion_carga` | El servicio | Clasificación fijo / optimizable por electrodoméstico (`UNIQUE` por contrato y electrodoméstico). |
| `plan_horario` | El servicio | Planes horarios generados (JSON). |
| `recomendacion` | Scripts SQL del proyecto | Recomendaciones y su estado. |
| `decisionrecomendacion` | Scripts SQL del proyecto | Una decisión por recomendación (`UNIQUE`). |

El servicio solo crea **sus propias tablas**. Las demás las gestionan los scripts SQL del proyecto, para no interferir con el esquema de otros equipos.

### 4.3. Colecciones en MongoDB

| Colección | Contenido |
|---|---|
| `ventanas_calculadas` | Cada cálculo completo: ventanas, electrodomésticos descartados con su motivo, balance y modelo usados. |
| `detalle_decisiones` | Cada decisión con su contexto extendido, aunque luego se reemplace en PostgreSQL. |

**Por qué dos bases de datos.** PostgreSQL guarda el **estado vigente**, con integridad referencial y restricciones (`CHECK`, `UNIQUE`). MongoDB guarda el **histórico**, sin un esquema rígido, para auditar y para entrenar a futuro un modelo que aprenda de las decisiones.

---

## 5. Lógica del servicio

### 5.1. Visión general del flujo

```mermaid
flowchart LR
    A[Disparador<br/>batch · evento · POST recalcular] --> B[Resolver contexto<br/>vivienda-api + electrodomesticos-api]
    B --> C[Precios del día<br/>tariff-service]
    B --> D[Consumo estimado<br/>prediction-service]
    C --> E[Cálculo de ventanas<br/>por electrodoméstico]
    D --> E
    E --> F[(PostgreSQL<br/>ventanas del día)]
    E --> G[(MongoDB<br/>histórico)]
    F --> H[Generación de<br/>recomendaciones]
    H --> I[Usuario decide<br/>aceptar · rechazar · ajustar]
    I --> J[(PostgreSQL + MongoDB)]
    I --> K[[RabbitMQ<br/>recomendacion.*]]
```

### 5.2. Paso 1: resolver el contexto del contrato

`UserClient.resolver_contexto` hace dos llamadas internas:

1. **`vivienda-api`** devuelve el cliente, el consumo mensual (`csKwhMes`) y la vivienda asociada al contrato.
2. **`electrodomesticos-api`** devuelve los electrodomésticos de esa vivienda: potencia, hora habitual, si son desplazables y si están activos. Se descartan los inactivos.

Si el contrato no existe, el servicio responde `404`. Si el contrato no tiene vivienda, no se piden electrodomésticos.

### 5.3. Paso 2: precios y predicción

- **Precios.** `TariffClient` pide al `tariff-service` los precios del día del contrato y los convierte a una lista de 24 posiciones, donde el índice es la hora del día. El `tariff-service` numera las horas de 1 a 24 y el servicio las traduce de 0 a 23. Las horas sin precio quedan vacías.
- **Predicción.** `PredictionClient` pide al `prediction-service` el consumo estimado de las próximas 48 horas, sin que lo guarde (`persistir=false`). Si no hay predicción, porque el medidor tiene poca historia (`404`) o el modelo no está cargado (`503`), el cálculo **continúa solo con precios**.

### 5.4. Paso 3: algoritmo de ventanas de oportunidad

Se analiza cada electrodoméstico. Los que no son desplazables se descartan con el motivo `electrodomestico_fijo`. Para los desplazables se hace lo siguiente.

**a) Mejor hora.** Entre las horas con precio se elige la que minimiza:

```
costo_ponderado(h) = precio(h) × (1 + consumo_estimado(h))
```

El precio es el factor principal. La predicción **penaliza las horas en que el hogar ya va a consumir mucho**, para no acumular carga en una sola hora.

**b) Ahorro.** Se compara con la hora habitual del electrodoméstico, suponiendo una hora de uso:

```
kWh          = potencia_W / 1000          (1000 W si no se informa)
costo_actual = precio(hora_habitual) × kWh
costo_ventana= precio(mejor_hora)    × kWh
ahorro_COP   = max(0, costo_actual − costo_ventana)
ahorro_%     = (precio_habitual − precio_mejor) / precio_habitual × 100
```

Si la hora habitual no tiene precio, no se puede estimar el ahorro y el electrodoméstico se descarta con el motivo `sin_ventana_compatible`.

**c) Confort.** La ventana se marca con **confort comprometido** (impacto `alto`) cuando la mejor hora coincide con la habitual, porque no hay nada que mover, o cuando el electrodoméstico no admite desplazamiento. Si no, el impacto es `bajo`.

**d) Puntuación.** Combina ahorro y confort según el **balance ahorro/confort** del usuario, un valor de 1 (máximo confort) a 100 (máximo ahorro). Se retiró en QA junto con el algoritmo anterior y se volvió a incluir en HAR-40 sobre el motor actual: ahora el ahorro es relativo al mayor de la vivienda y el confort mide cuánto se mueve el uso (ver `OPTIMIZATION-SERVICE-API.md` §3.0). La fórmula original era:

```
ahorro_score  = ahorro_% / 100                 (entre 0 y 1)
confort_score = 0 si confort comprometido, 1 si no
puntuación    = (100 − balance)/100 × confort_score + balance/100 × ahorro_score
```

Con el balance cerca de 1 pesa más no afectar el confort; con el balance cerca de 100 pesa más el ahorro. El balance se lee de `preferenciaconfort` en `vivienda-api` (50 si la vivienda no lo guardó) y la puntuación ordena el ranking.

**Ejemplo.** Una lavadora de 2000 W que se usa a las 19:00:

| Concepto | Valor |
|---|---|
| Precio a las 19:00 (habitual) | 900 COP/kWh |
| Precio a las 02:00 (mejor hora) | 600 COP/kWh |
| kWh por uso | 2 |
| Ahorro | (900 − 600) × 2 = **600 COP por uso** |
| Ahorro relativo | 300 / 900 = **33,3 %** |
| Confort | bajo (sí se puede mover) |
| Puntuación (balance 50) | 0,5 × 1 + 0,5 × 0,333 = **0,67** |

**e) Persistencia.** Se **reemplazan** las ventanas del día del contrato en PostgreSQL y se agrega el cálculo completo a MongoDB, incluidos los electrodomésticos descartados. Como el reemplazo es por día, **recalcular varias veces no duplica datos**.

### 5.5. Paso 4: de ventanas a recomendaciones

`RecomendacionesService.generar` toma las ventanas **de hoy** que no comprometen el confort y tienen vivienda asociada, y las convierte en recomendaciones en estado `pendiente`:

| Prioridad | Regla |
|---|---|
| 1, alta | Ahorro > 30 % **y** confort bajo |
| 2, media | Ahorro > 15 % |
| 3, baja | El resto |

Antes de crear las nuevas recomendaciones se borran **solo las pendientes del día**. Las que el usuario ya aceptó o rechazó se conservan, así que un recálculo no borra su historial.

En el ejemplo, la lavadora (33,3 % y confort bajo) queda con **prioridad 1**.

### 5.6. Paso 5: decisiones del usuario

```mermaid
stateDiagram-v2
    [*] --> pendiente: recálculo
    pendiente --> aplicada: aceptar / ajustar(hora)
    pendiente --> descartada: rechazar(motivo)
```

`DecisionesService` procesa cada decisión en tres pasos:

1. **Validación.** La recomendación debe existir y pertenecer al contrato de la ruta; si no, responde `404`. Esto impide decidir sobre recomendaciones de otro cliente.
2. **PostgreSQL, en una sola transacción.** Cambia el estado de la recomendación y guarda o actualiza la decisión. Si algo falla se hace *rollback* y no queda un estado a medias.
3. **Efectos secundarios tolerantes a fallos.** Se guarda el detalle en MongoDB y se publica el evento `recomendacion.aceptada`, `.rechazada` o `.ajustada`. Si MongoDB o RabbitMQ fallan, el error se registra en el log y **la respuesta al usuario es exitosa igual**, porque la decisión ya está guardada.

Hay dos operaciones complementarias:
- **Ajustar** valida la hora elegida (`HH:MM`); si es inválida responde `422`.
- **Aceptar en lote** procesa cada recomendación por separado: si una falla, las demás se aceptan igual, y se devuelve el resultado de cada una.

### 5.7. Disparadores del recálculo

Todos los disparadores llaman a la misma función, `tasks/recalculo.py::recalcular_contrato`, que abre y cierra su propia sesión de base de datos:

| Disparador | Momento | Alcance |
|---|---|---|
| **Batch diario** (APScheduler) | 05:00, zona `America/Bogota` | Todos los contratos activos. Si un contrato falla, los demás siguen. |
| **Eventos** de RabbitMQ | `tarifa.publicada`, `prediccion.generada`, `preferencias.actualizadas`, `electrodomestico.actualizado` | El contrato indicado en el mensaje, o todos si el mensaje no indica uno. |
| **Bajo demanda** | `POST /oportunidades/{no_contrato}/{cod_retail}/recalcular` | Un contrato. |

El consumidor procesa **un mensaje a la vez** (`prefetch_count=1`) y no reencola los mensajes que fallan, para evitar ciclos infinitos.

### 5.8. Módulos complementarios

- **Períodos críticos (HAR-30).** Marca como críticas las horas cuyo precio está en el 20 % más caro del día (percentil 80) y agrupa las consecutivas en franjas con su precio promedio. Indica al usuario cuándo *evitar* consumir.
- **Cargas flexibles.** Clasifica cada electrodoméstico como `optimizable` (desplazable) o `fijo`.
- **Plan horario (HAR-33).** Ordena las ventanas por ahorro y asigna cada hora de inicio a un solo electrodoméstico.

---

## 6. Integración con otros microservicios

### 6.1. Cambios en los otros servicios

Para que el servicio funcione sin un usuario conectado y con la clave de contrato, se agregaron endpoints en otros tres servicios:

| Servicio | Endpoint nuevo | Devuelve |
|---|---|---|
| `harmoniwatts-vivienda-api` | `GET /api/v1/internal/contratos` | Contratos de clientes activos (para el batch). |
| `harmoniwatts-vivienda-api` | `GET /api/v1/internal/contratos/{noContrato}/{codComercializadora}` | Cliente, ubicación tarifaria, consumo mensual y vivienda. |
| `harmoniwatts-electrodomesticos-api` | `GET /api/v1/internal/contratos/{noContrato}/{codComercializadora}/electrodomesticos` | Electrodomésticos de la vivienda del contrato. |
| `tariff-service` | `GET /api/v1/tariff/active/daily-bands/contrato/{no_contrato}/{cod_comercializadora}` | Precios de las 24 horas del día. |

En los dos servicios Java se agregaron consultas a los repositorios (búsqueda por contrato), un servicio y un controlador internos, y DTOs de respuesta. En `electrodomesticos-api` se mapearon como **solo lectura** las columnas `numero_contrato` y `cod_comercializadora` de `vivienda`. Ningún endpoint existente cambió.

### 6.2. Seguridad entre servicios

Los endpoints `/api/v1/internal/**` usan una **cadena de seguridad independiente** de la del usuario:

- **Cadena 1** (`@Order(1)`, solo `/internal/**`): exige la cabecera `X-Service-Token` con el valor compartido `HW_SERVICE_TOKEN`. La comparación se hace en tiempo constante (`MessageDigest.isEqual`), para no filtrar información por diferencias de tiempo. Si el servicio no tiene token configurado, **rechaza todas las llamadas**: falla de forma segura.
- **Cadena 2** (`@Order(2)`, el resto de rutas): sigue igual, con el JWT de Keycloak.

En la construcción apareció un problema: cuando un endpoint interno lanzaba `ResponseStatusException(404)`, Spring reenviaba la petición a `/error`. Esa ruta pasa por la cadena JWT, así que el `404` llegaba como `401`. Se resolvió devolviendo `ResponseEntity.of(Optional)`, que responde el `404` directamente.

### 6.3. Manejo de fallos de integración

| Situación | Respuesta del servicio |
|---|---|
| El contrato no existe en `vivienda-api` | `404` |
| `prediction-service` sin predicción (`404`/`503`) | Continúa solo con precios |
| `tariff-service` sin precios u otro error | `502` |
| Un servicio no responde | `502` |
| Token mal configurado (`401` de otro servicio) | `502`: es un error de configuración del sistema, no del cliente |

---

## 7. Decisiones de diseño

| Decisión | Alternativa descartada | Justificación |
|---|---|---|
| Identificar por contrato | Por usuario de Keycloak | El batch y los eventos corren sin usuario; el contrato es la clave común a todos los servicios. |
| Endpoints internos con token de servicio | Reenviar el JWT del usuario | El JWT no existe fuera de una petición del usuario; además el servicio necesita leer contratos que no son del usuario conectado (batch). |
| PostgreSQL + MongoDB | Solo una base | Estado vigente con integridad, más un histórico flexible para auditoría y aprendizaje. |
| Reemplazar las ventanas del día | Acumular | Recálculos repetibles sin duplicar datos. |
| Conservar las recomendaciones decididas | Regenerarlo todo | No se pierde el historial del usuario. |
| Efectos secundarios tolerantes a fallos | Fallar toda la operación | La decisión del usuario es lo importante; la auditoría y los eventos son secundarios. |
| Continuar sin predicción | Fallar | Un medidor nuevo sin historia igual recibe recomendaciones basadas en precios. |
| Solo crear las tablas propias | `create_all` de todo | No modificar el esquema que gestionan los scripts SQL del proyecto. |

---

## 8. Validación

| Prueba | Resultado |
|---|---|
| Compilación de todo el código Python (`compileall`) | Correcta |
| Pruebas de humo del servicio (clientes con servicios simulados, algoritmos, generación de recomendaciones, recálculo, consumidor de eventos, tablas creadas, endpoints) | Todas correctas |
| Pruebas de humo de `tariff-service` (mapeo de `no_contrato`, consulta por contrato, ruta nueva `200`/`404`, ruta existente intacta) | Todas correctas |
| Serialización de las respuestas de decisión | Correcta |
| Código Java de `vivienda-api` y `electrodomesticos-api` | **Revisado manualmente, no compilado.** En el entorno no había Maven, la versión local de Java era la 1.8 y Docker no estaba en ejecución. |

**Pendiente de validación:** compilar los servicios Java y hacer una prueba de extremo a extremo con todos los servicios en Docker usando la colección de Postman.

---

## 9. Limitaciones y trabajo futuro

| Limitación | Efecto | Trabajo futuro |
|---|---|---|
| Balance ahorro/confort solo ordena (HAR-40) | El balance cambia el orden del ranking, no la hora elegida. | Usarlo también al elegir la hora (p. ej. limitar el desplazamiento con balance bajo) y el deslizador en la interfaz. |
| Horas desplazables fijas en 3, sin límite real de desplazamiento | Una ventana puede quedar lejos de la hora habitual. | Agregar el dato a `electrodomesticos-api` y limitar la búsqueda a `hora_habitual ± horas_desplazables`. |
| Algoritmo voraz, de una hora de uso, aparato por aparato | No hay una optimización global ni se considera la potencia simultánea. | Formular el plan diario como un problema de optimización con restricciones (HAR-33). |
| Las decisiones no retroalimentan el modelo | No hay aprendizaje todavía (HAR-41). | Usar `detalle_decisiones` para ajustar las prioridades o el balance por usuario. |
| Simulación sin recálculo del ahorro | El usuario no ve el ahorro de la hora alternativa (HAR-36). | Recalcular con la curva de precios del día. |
| Umbral fijo (percentil 80) en períodos críticos | Con precios planos marca casi todo el día. | Umbral relativo al promedio y configurable por el usuario. |
| Oportunidades y plan sin filtro de fecha | Mezclan ventanas de varios días. | Filtrar por la fecha pedida. |
| Ahorro estimado, no medido | No valida el beneficio real (HAR-45). | Comparar el consumo real (`consumption-service`) con la línea base. |
| Sin `/health` ni pruebas automatizadas | Monitoreo y regresiones manuales. | Agregar endpoints de salud y pruebas con `pytest`. |
| Clientes HTTP y MongoDB creados por petición; contraseña por defecto en `config.py` | Ineficiencia y riesgo de configuración. | Clientes compartidos en el ciclo de vida de la app; quitar los secretos del código. |

---

## 10. Despliegue

1. Ejecutar la migración `backend/optimization-service/migrations/001_recomendacion_contrato.sql`.
2. Definir el mismo `HW_SERVICE_TOKEN` en `vivienda-api`, `electrodomesticos-api` y `optimization-service`.
3. Agregar `optimization-service` al `docker-compose.yml` (puerto `8008`), con acceso a PostgreSQL, MongoDB y RabbitMQ.
4. Compilar y desplegar las nuevas versiones de `vivienda-api`, `electrodomesticos-api` y `tariff-service`.
5. Verificar con la colección de Postman: primero `POST .../recalcular` y después los endpoints de consulta.

---

## 11. Conclusión

El `optimization-service` implementa el núcleo de valor de HarmoniWatts: convierte tarifas, predicciones y datos del hogar en recomendaciones concretas, priorizadas y trazables.

La construcción partió de un andamiaje que no funcionaba. Se corrigieron los errores críticos y se completó el flujo con una integración por contrato, segura entre servicios y tolerante a fallos. El servicio se ejecuta solo cada día y cada vez que cambian sus datos de entrada.

Las limitaciones identificadas, sobre todo las preferencias reales del usuario y el aprendizaje a partir de sus decisiones, son la base del trabajo siguiente.
