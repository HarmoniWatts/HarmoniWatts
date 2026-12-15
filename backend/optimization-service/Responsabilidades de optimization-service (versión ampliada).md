# Responsabilidades de `optimization-service` (versión ampliada)

HarmoniWatts · Propuesta del 13 de diciembre de 2026. Amplía la versión anterior para cubrir las historias HAR-29, HAR-30, HAR-33, HAR-34, HAR-35, HAR-36, HAR-37, HAR-40 y HAR-41. Lo marcado con *(nuevo)* no estaba en la versión anterior.

`optimization-service` es el **núcleo de valor** de HarmoniWatts. Su responsabilidad principal es **decidir cuándo y cómo consumir** para maximizar el ahorro sin comprometer el confort, y dejar trazabilidad de esas decisiones. Lee datos maestros de otros servicios y produce decisiones analíticas; nunca es dueño de datos maestros ni de la ingesta.

---

## 1. Responsabilidades principales

### 1.1 Generación de ventanas de oportunidad (HAR-29)

- Cruzar la **predicción de consumo** (`prediction-service`), el **perfil de consumo** del medidor (`prediction-service`, clustering de HAR-27), la **tarifa por franja** (`tariff-service`) y las **preferencias de confort** (`user-service`).
- Calcular, por electrodoméstico desplazable, las **ventanas horarias** donde conviene consumir, a diario.
- Calcular el **ahorro potencial** (COP y %) frente al patrón de uso actual del usuario, con **una sola fórmula de ahorro estimado** que reutilizan las recomendaciones, el ahorro acumulado y los reportes *(nuevo)*.
- Aplicar **restricciones de confort**: horarios no interrumpibles, temperatura preferida y preferencias explícitas.
- Calcular el **horizonte de 24 a 48 horas** cuando haya tarifas del día siguiente *(nuevo)*.
- Generar un **ranking** de oportunidades ordenado por una **puntuación** que combina ahorro y confort. El peso entre ambos es un parámetro, con un valor por defecto *(nuevo, ver 1.6)*.

### 1.2 Identificación de períodos críticos *(nuevo, HAR-30)*

- Detectar las franjas de **alto precio** sobre la misma curva de precios que usa el cálculo de ventanas, como «ventanas a evitar».
- Usar un **umbral dinámico** (por defecto, el 20 % más caro del rango del día) y considerar la **duración** del período.
- Respetar el **umbral que el usuario configure**; ese dato vive en `user-service`.
- Emitir un evento para que `notification-service` genere la alerta.

### 1.3 Clasificación de cargas flexibles (HAR-28)

- Detectar qué electrodomésticos son **optimizables** y cuáles **fijos**, a partir de patrones de uso y atributos (`es_desplazable`, `horas_desplazables`).
- Calcular la **flexibilidad potencial** (horas de desplazamiento posibles) por electrodoméstico.
- Sugerir la clasificación al usuario y **respetar la confirmación o corrección** que haga en `user-service`.

### 1.4 Generación de recomendaciones accionables (HAR-34)

- Convertir cada ventana de oportunidad en una **recomendación concreta** («mueve la lavadora de 18:00 a 02:00»).
- Estimar el **ahorro** y el **impacto en confort** de cada recomendación.
- Incluir un **motivo estructurado** *(nuevo)*: precio de la ventana, precio habitual y variación porcentual, para que la interfaz muestre contexto como «porque el precio baja un 30 %».
- **Priorizar** y **agrupar por día y prioridad** *(nuevo)*, de modo que el usuario vea primero las de mayor valor.
- La redacción final en lenguaje natural y los botones son de la interfaz; el servicio entrega los datos y una plantilla de texto.

### 1.5 Plan horario diario *(nuevo, HAR-33)*

- Generar un **plan diario** con la hora de inicio de cada electrodoméstico flexible, a 24 a 48 horas.
- **Persistir** el plan para compararlo después con la ejecución real.
- Entregarlo en dos fases:
  - **Fase 1:** plan voraz, con la mejor ventana por electrodoméstico.
  - **Fase 2:** optimización global entre electrodomésticos (programación lineal o heurística), que resuelve conflictos de potencia simultánea. Puede ir después del Release 3.

### 1.6 Balance costo-confort *(nuevo, HAR-40)*

- Aplicar en la puntuación un **peso costo-confort** (de «máximo ahorro» a «máximo confort»).
- Leer ese peso desde `user-service`, donde el usuario lo ajusta, y **recalcular** ventanas y recomendaciones cuando cambie.

### 1.7 Gestión del ciclo de vida de la recomendación (HAR-35, HAR-36, HAR-37)

- Exponer `POST /recomendaciones/{no_contrat}/{cod_retail}/aceptar` y `/rechazar`. En el rechazo, el **motivo es opcional** *(nuevo)*.
- Exponer `POST /recomendaciones/{no_contrat}/{cod_retail}/ajustar` *(nuevo)*, que recibe una hora distinta a la sugerida.
  - Antes de confirmar, devuelve el **ahorro estimado para esa hora** mediante una simulación.
  - **Rechaza** horas que violen las restricciones de confort.
- Exponer la **aceptación en lote** *(nuevo)*, con resultado de éxito o error por cada recomendación.
- Actualizar el estado: `pendiente` → `aceptada` / `rechazada` / `ajustada` / `ejecutada`.
- Si la aceptación implica cambiar una preferencia, coordinar con `user-service`.
- Emitir evento para `notification-service` (aviso al usuario).

### 1.8 Registro y trazabilidad de decisiones (HAR-41)

- Persistir cada decisión en `DecisionRecomendacion`: ID de la recomendación, decisión tomada (aceptar, rechazar o ajustar), marca de tiempo, **valor ajustado** si aplica *(nuevo)*, usuario y sesión, alternativas descartadas, restricciones aplicadas y modelo usado.
- Permitir **auditoría** y **aprendizaje** (reentrenamiento del clasificador, ajuste de heurísticas y de la puntuación).
- Exponer el historial para `report-service` (informe mensual) y para el usuario.

### 1.9 Datos para ahorro e indicadores *(nuevo)*

- Exponer el **ahorro estimado por recomendación** y las decisiones aceptadas, para que `billing-estimation-service` y `report-service` calculen el ahorro acumulado y el ahorro real (HAR-18, HAR-45).
- Exponer el **impacto en confort** de cada recomendación, como insumo de los indicadores de confort (HAR-19).
- El cálculo del consumo real frente al consumo simulado sin optimización **no** es de este servicio.

---

## 2. Responsabilidades secundarias

### 2.1 Reacción a eventos

Recalcular ventanas, períodos críticos y plan cuando:

- Se publica una nueva tarifa (`tarifa.publicada`).
- Se genera una nueva predicción (`prediccion.generada`).
- El usuario cambia preferencias, el peso costo-confort o cargas flexibles (`preferencias.actualizadas`, `electrodomestico.actualizado`).

Un **batch diario** (05:00 America/Bogota) actúa como respaldo.

### 2.2 Exposición de API

| Endpoint | Para qué | Historia |
| --- | --- | --- |
| `GET /oportunidades` | Ranking de ventanas | HAR-29 |
| `GET /periodos-criticos` | Franjas de alto precio *(nuevo)* | HAR-30 |
| `GET /cargas-flexibles` | Clasificación sugerida *(nuevo)* | HAR-28 |
| `GET /recomendaciones` | Recomendaciones agrupadas por día y prioridad | HAR-34 |
| `POST /recomendaciones/{no_contrat}/{cod_retail}/aceptar` | Aceptar | HAR-35 |
| `POST /recomendaciones/{no_contrat}/{cod_retail}/rechazar` | Rechazar, con motivo opcional | HAR-35 |
| `POST /recomendaciones/{no_contrat}/{cod_retail}/ajustar` | Ajustar la hora *(nuevo)* | HAR-36 |
| `GET /recomendaciones/{no_contrat}/{cod_retail}/simulacion?hora=` | Ahorro estimado y validez de una hora *(nuevo)* | HAR-36 |
| `POST /recomendaciones/lote/aceptar` | Aceptar varias a la vez *(nuevo)* | HAR-37 |
| `GET /plan?fecha=` | Plan horario del día *(nuevo)* | HAR-33 |
| `GET /decisiones` | Historial de decisiones (auditoría) | HAR-41 |

### 2.3 Persistencia

| Entidad | Contenido |
| --- | --- |
| `VentanaOportunidad` | Ventanas calculadas, con precio, ahorro, puntuación y peso costo-confort usado. |
| `PeriodoCritico` *(nuevo)* | Franjas de alto precio, umbral aplicado y duración. |
| `Recomendacion` | Recomendación con ID estable, electrodoméstico, hora sugerida, ahorro, impacto en confort, motivo, prioridad y estado. |
| `DecisionRecomendacion` | Trazabilidad de decisiones (ver 1.8). |
| `ClasificacionCarga` | Sugerencias de flexibilidad. |
| `PlanHorario` *(nuevo)* | Plan diario con la hora de inicio por electrodoméstico y su versión. |

### 2.4 Eventos emitidos *(nuevo)*

- `recomendacion.aceptada` y `recomendacion.rechazada`, para `notification-service`.
- `periodo_critico.detectado`, para las alertas de HAR-30.
- `ventana.proxima`, para los recordatorios proactivos de HAR-39. Los avisos push los envía `notification-service`.

---

## 3. Dependencias de entrada

| Servicio | Qué lee |
| --- | --- |
| `prediction-service` | Predicción horaria y perfil del medidor (clustering). |
| `tariff-service` | Tarifa activa, franjas y precios, incluidos los del día siguiente cuando existan. |
| `user-service` | Preferencias de confort (HAR-4), peso costo-confort, umbral de período crítico, electrodomésticos y `es_desplazable`. |

HAR-29 no puede aplicar el confort completo hasta que HAR-4 esté disponible en `user-service`.

---

## 4. Lo que NO es su responsabilidad

| Actividad | Dueño real |
| --- | --- |
| CRUD de preferencias de confort, peso costo-confort y umbral de período crítico | `user-service` |
| CRUD de electrodomésticos y `es_desplazable` | `user-service` |
| Predicción de consumo y perfil del medidor | `prediction-service` |
| Tarifa activa, franjas, componentes y catálogo de tarifas del mercado | `tariff-service` |
| Recomendación de cambio de tarifa (HAR-31) | `tariff-service` y `billing-estimation-service` |
| Ingesta de consumo | `consumption-service` |
| Notificaciones push y correo, y programación de avisos | `notification-service` |
| Generación de informes PDF y CSV, y exportación de datos | `report-service` |
| Autenticación y roles | `auth-service` |
| Costos históricos, ahorro acumulado y consumo real frente al simulado | `billing-estimation-service` (o `consumption-service` si ya calcula costo por hora) |

**Regla:** `optimization-service` **lee** datos maestros (vía API) y **produce** decisiones analíticas; nunca es dueño de datos maestros ni de ingesta.

---

## 5. Cobertura de historias de usuario

| Historia | Cobertura en el backend | Sección |
| --- | --- | --- |
| HAR-29 Ventanas de oportunidad | Total | 1.1 |
| HAR-34 Recomendaciones accionables | Total (la interfaz es aparte) | 1.4 |
| HAR-35 Aceptación de recomendaciones | Total | 1.7 |
| HAR-41 Registro de decisiones | Total | 1.8 |
| HAR-30 Períodos críticos | Total, con la alerta vía `notification-service` | 1.2 |
| HAR-36 Ajuste de recomendaciones | Total en backend; el aprendizaje depende de HAR-41 | 1.7 |
| HAR-37 Programación en lote | Total en backend | 1.7 |
| HAR-40 Balance costo-confort | Parcial: puntuación y recálculo; el control y la preferencia son de `user-service` y la interfaz | 1.6 |
| HAR-33 Plan horario óptimo | Parcial: fase 1 voraz; la optimización global queda para después | 1.5 |
| HAR-28 Cargas flexibles | Total en diseño; la historia está certificada y hay que confirmar dónde se implementó | 1.3 |
| HAR-18, HAR-45, HAR-46 Ahorro e informes | Parcial: solo los datos (ahorro estimado y decisiones) | 1.9 |
| HAR-19 Indicadores de confort | Parcial: solo el impacto en confort por recomendación | 1.9 |
| HAR-39 Recordatorios proactivos | Mínimo: el evento `ventana.proxima` | 2.4 |

Quedan fuera de este servicio: HAR-4 (`user-service`), HAR-31 (tarifas y facturación), HAR-47 y HAR-48 (`report-service`).

---

## 6. Decisiones abiertas

1. **Dónde está HAR-28.** La historia está certificada, pero esta versión asigna la clasificación de cargas a este servicio. Hay que confirmar dónde se implementó y decidir si se migra a `ClasificacionCarga` o se documenta como excepción.
2. **Fórmula del ahorro estimado.** Debe definirse una sola, con una línea base clara (consumo a la hora habitual frente a la hora sugerida), porque la usan HAR-34, HAR-18 y HAR-45.
3. **Escala del peso costo-confort.** Falta fijar el rango, el valor por defecto y cómo entra en la puntuación.
4. **Alcance de HAR-33 para el Release 3.** Quedó propuesto solo con la fase 1 voraz.
5. **Propietario del perfil de consumo.** Hoy el clustering vive en `prediction-service`; hay que acordar cómo lo consulta este servicio.

---

## 7. Resumen en una frase

`optimization-service` **decide** cuándo conviene consumir (ventanas de oportunidad y períodos críticos), **clasifica** qué cargas son flexibles, **genera** recomendaciones accionables y un plan diario, **gestiona** su aceptación, rechazo, ajuste y lote, **registra** por qué tomó cada decisión y **reacciona** a cambios de tarifa, predicción o preferencias, respetando siempre el confort del usuario.

## 8. Tabla resumen

| Dimensión | Responsabilidad |
| --- | --- |
| **Entrada** | Predicción, perfil del medidor, tarifa, preferencias, peso costo-confort, cargas flexibles |
| **Procesamiento** | Cruce, puntuación costo-confort, optimización y aplicación de restricciones de confort |
| **Salida** | Ventanas, períodos críticos, ranking, recomendaciones, plan horario y decisiones registradas |
| **Persistencia** | `VentanaOportunidad`, `PeriodoCritico`, `Recomendacion`, `DecisionRecomendacion`, `ClasificacionCarga`, `PlanHorario` |
| **Reactividad** | Eventos y batch diario |
| **API** | `/oportunidades`, `/periodos-criticos`, `/cargas-flexibles`, `/recomendaciones`, `/plan`, `/decisiones` |
| **NO hace** | Datos maestros, ingesta, predicción, notificación, reportes, catálogo de tarifas ni cálculo del ahorro real |
