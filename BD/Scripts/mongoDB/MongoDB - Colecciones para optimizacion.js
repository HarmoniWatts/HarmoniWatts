// =====================================================
// MONGODB - COLECCIONES
// =====================================================



// -----------------------------------------------------
// AHORRO_REAL - Cálculos de ahorro efectivo
// -----------------------------------------------------
db.createCollection("ahorro_real", {
  validator: {
    $jsonSchema: {
      bsonType: "object",
      required: ["id_vivienda", "periodo_inicio", "periodo_fin"],
      properties: {
        _id: { bsonType: "objectId" },
        id_vivienda: { bsonType: "int" },
        periodo_inicio: { bsonType: "date" },
        periodo_fin: { bsonType: "date" },
        consumo_real_kwh: { bsonType: "double" },
        consumo_simulado_base_kwh: { bsonType: "double" },
        ahorro_eur: { bsonType: "double" },
        ahorro_porcentual: { bsonType: "double" },
        co2_evitado_kg: { bsonType: "double" },
        desglose_recomendaciones: {
          bsonType: "array",
          items: {
            bsonType: "object",
            properties: {
              id_recomendacion: { bsonType: "int" },
              electrodomestico: { bsonType: "string" },
              ahorro_estimado: { bsonType: "double" },
              ahorro_real: { bsonType: "double" },
              aceptada: { bsonType: "bool" }
            }
          }
        },
        fecha_calculo: { bsonType: "date" }
      }
    }
  }
})

db.ahorro_real.createIndex({ id_vivienda: 1, periodo_inicio: -1 })

// -----------------------------------------------------
// SIMULACIONES_TARIFARIAS - Resultados de simulaciones
// -----------------------------------------------------
db.createCollection("simulaciones_tarifarias", {
  validator: {
    $jsonSchema: {
      bsonType: "object",
      required: ["id_usuario", "fecha_simulacion", "tarifa_origen", "tarifa_destino"],
      properties: {
        _id: { bsonType: "objectId" },
        id_usuario: { bsonType: "int" },
        fecha_simulacion: { bsonType: "date" },
        tarifa_origen: {
          bsonType: "object",
          properties: {
            id_tarifa: { bsonType: "int" },
            nombre: { bsonType: "string" }
          }
        },
        tarifa_destino: {
          bsonType: "object",
          properties: {
            id_tarifa: { bsonType: "int" },
            nombre: { bsonType: "string" }
          }
        },
        periodo_inicio: { bsonType: "date" },
        periodo_fin: { bsonType: "date" },
        consumo_total_kwh: { bsonType: "double" },
        costo_origen: { bsonType: "double" },
        costo_destino: { bsonType: "double" },
        ahorro_estimado: { bsonType: "double" },
        ahorro_porcentual: { bsonType: "double" },
        desglose_horario: {
          bsonType: "array",
          items: {
            bsonType: "object",
            properties: {
              fecha: { bsonType: "date" },
              hora: { bsonType: "int" },
              consumo: { bsonType: "double" },
              precio_origen: { bsonType: "double" },
              precio_destino: { bsonType: "double" },
              costo_origen: { bsonType: "double" },
              costo_destino: { bsonType: "double" }
            }
          }
        },
        tipo_simulacion: { bsonType: "string", enum: ["cambio_tarifa", "cambio_habitos", "inversion_solar"] }
      }
    }
  }
})

db.simulaciones_tarifarias.createIndex({ id_usuario: 1, fecha_simulacion: -1 })

// -----------------------------------------------------
// TARIFAS_HISTORICAS_MENSUALES - Snapshots mensuales
// -----------------------------------------------------
db.createCollection("tarifas_historicas_mensuales", {
  validator: {
    $jsonSchema: {
      bsonType: "object",
      required: ["id_tarifa", "anio", "mes", "valores_completos"],
      properties: {
        _id: { bsonType: "objectId" },
        id_tarifa: { bsonType: "int", description: "Referencia a Tarifa.id_tarifa en PostgreSQL" },
        anio: { bsonType: "int" },
        mes: { bsonType: "int" },
        valores_completos: {
          bsonType: "object",
          properties: {
            valores_franja: {
              bsonType: "object",
              properties: {
                F1: { bsonType: "double" },
                F2: { bsonType: "double" },
                F3: { bsonType: "double" },
                F4: { bsonType: "double" },
                F5: { bsonType: "double" },
                F6: { bsonType: "double" },
                F7: { bsonType: "double" },
                F8: { bsonType: "double" }
              }
            },
            componentes: {
              bsonType: "object",
              properties: {
                cu_base: { bsonType: "double" },
                cu_aplicado: { bsonType: "double" },
                cargo_consumo: { bsonType: "double" }
              }
            },
            definicion_horas: {
              bsonType: "object",
              properties: {
                F1: { bsonType: "string" },
                F2: { bsonType: "string" },
                F3: { bsonType: "string" },
                F4: { bsonType: "string" },
                F5: { bsonType: "string" },
                F6: { bsonType: "string" },
                F7: { bsonType: "string" },
                F8: { bsonType: "string" }
              }
            }
          }
        },
        fecha_archivo: { bsonType: "date" }
      }
    }
  }
})

db.tarifas_historicas_mensuales.createIndex({ id_tarifa: 1, anio: -1, mes: -1 })

// -----------------------------------------------------
// COMPARATIVAS_ANONIMAS - Análisis comparativo
// -----------------------------------------------------
db.createCollection("comparativas_anonimas", {
  validator: {
    $jsonSchema: {
      bsonType: "object",
      required: ["id_vivienda", "periodo", "grupo_similar_id"],
      properties: {
        _id: { bsonType: "objectId" },
        id_vivienda: { bsonType: "int" },
        periodo: { bsonType: "date" },
        grupo_similar_id: { bsonType: "string" },
        consumo_promedio_grupo: { bsonType: "double" },
        ahorro_promedio_grupo: { bsonType: "double" },
        percentil_usuario: { bsonType: "int" },
        metadatos_grupo: {
          bsonType: "object",
          properties: {
            tamano_grupo: { bsonType: "int" },
            criterios_similitud: { bsonType: "array", items: { bsonType: "string" } }
          }
        },
        fecha_calculo: { bsonType: "date" }
      }
    }
  }
})

db.comparativas_anonimas.createIndex({ id_vivienda: 1, periodo: -1 })