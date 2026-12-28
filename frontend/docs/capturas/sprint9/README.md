# Capturas Sprint 9 — Recomendaciones accionables

Capturas del entorno local (Docker + `ng serve`) del 27/12/2026, con una cuenta de prueba local y una vivienda de prueba en Cali (estrato 3) con la tarifa real de diciembre de 2026 ($843–$861/kWh). Tema oscuro, 1366 px de ancho.

| Archivo | Qué muestra | Historia |
|---|---|---|
| `HAR-34-01-recomendaciones-accionables.jpg` | Recomendaciones de hoy: qué encender, a qué hora, cuánto dura y cuánto se ahorra | HAR-34 |
| `HAR-35-01-aceptada.jpg` | Recomendación aceptada con un clic; queda en estado «Aceptada» | HAR-35 |
| `HAR-35-02-rechazo-con-motivo.jpg` | Rechazo con motivo opcional | HAR-35 |
| `HAR-35-03-estados-aceptada-rechazada.jpg` | Estados «Aceptada», «Aceptada a las 00:00» y «Rechazada» con su motivo | HAR-35 |
| `HAR-36-01-simulacion-con-conflicto.jpg` | Cambiar hora: la simulación avisa del cruce con otro uso y bloquea la confirmación | HAR-36 |
| `HAR-36-02-simulacion-valida.jpg` | Simulación válida: costo habitual, sugerido y a la hora elegida, y ahorro | HAR-36 |
| `HAR-36-03-ajuste-confirmado.jpg` | Ajuste guardado: «Aceptada a las 00:00» | HAR-36 |
| `HAR-37-01-seleccion-lote.jpg` | «Seleccionar todas» y «Aceptar seleccionadas (2)» | HAR-37 |
| `HAR-37-02-lote-aceptado.jpg` | «2 recomendaciones aceptadas de una vez» | HAR-37 |
| `HAR-18-01-ahorro-acumulado.jpg` | Ahorro acumulado ($58 = 23 + 12 + 9 + 14), electrodoméstico que más ahorra y kWh movidos | HAR-18 |
| `HAR-41-01-historial-decisiones.jpg` | «Tus decisiones»: historial con fecha, estado, motivo y ahorro, y lo aprendido por electrodoméstico | HAR-41 |
| `HAR-30-01-horas-caras-de-hoy.jpg` | Franjas críticas del día (09–12 h y 18–22 h) y precio por hora | HAR-30 |
| `HAR-40-01-maximo-confort.jpg` | Balance en máximo confort: ±2 h y ningún cambio propuesto | HAR-40 |
| `HAR-40-02-maximo-ahorro.jpg` | Balance en máximo ahorro: cualquier hora; las recomendaciones se recalculan (5) | HAR-40 |

El KPI de ahorro del dashboard (HAR-18) solo se muestra con un contrato real de comercializadora, que la vivienda de prueba no tiene. Ese comportamiento lo cubren las pruebas del insights-service (`savingsSource`).
