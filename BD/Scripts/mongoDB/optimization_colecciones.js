// =====================================================
// MONGODB - optimization-service (v2)
// Clave de negocio: (no_contrato, cod_comercializadora)
// id_cliente, serie_medidor, id_vivienda son opcionales.
// =====================================================


// Campos comunes a todas las colecciones (se repiten en cada $jsonSchema)
const IDENTIFICADORES = {
  no_contrato: {
    bsonType: "string",
    description: "Número de contrato/cuenta en la API externa de la comercializadora"
  },
  cod_comercializadora: {
    bsonType: "string",
    description: "Código de la comercializadora (FK lógica a comercializadora.cod_comercializadora)"
  },
  id_cliente: {
    bsonType: "int",
    description: "Opcional. FK lógica a cliente.id_cliente en PostgreSQL"
  },
  serie_medidor: {
    bsonType: "string",
    description: "Opcional. Serie/id del contador en la API externa"
  },
  id_vivienda: {
    bsonType: "int",
    description: "Opcional. FK lógica a vivienda.id_vivienda en PostgreSQL"
  }
};


// -----------------------------------------------------
// 1. VENTANAS_CALCULADAS
// -----------------------------------------------------
db.createCollection("ventanas_calculadas", {
  validator: {
    $jsonSchema: {
      bsonType: "object",
      required: ["no_contrato", "cod_comercializadora", "fecha_calculo", "ventanas"],
      properties: {
        _id: { bsonType: "objectId" },
        ...IDENTIFICADORES,
        fecha_calculo: { bsonType: "date" },
        balance_usado: { bsonType: "int", minimum: 1, maximum: 100 },
        modelo_usado: { bsonType: "string" },
        ventanas: {
          bsonType: "array",
          items: {
            bsonType: "object",
            required: ["id_electro", "hora_inicio", "hora_fin", "ahorro_cop"],
            properties: {
              id_electro: { bsonType: "int" },
              nombre_electro: { bsonType: "string" },
              hora_inicio: { bsonType: "string" },
              hora_fin: { bsonType: "string" },
              dias_semana: { bsonType: "array", items: { bsonType: "string" } },
              ahorro_cop: { bsonType: "double" },
              ahorro_pct: { bsonType: "double" },
              impacto_confort: { bsonType: "string", enum: ["bajo","medio","alto"] },
              confort_comprometido: { bsonType: "bool" },
              motivo_confort: { bsonType: "string" },
              puntuacion: { bsonType: "double" }
            }
          }
        },
        descartadas: {
          bsonType: "array",
          items: {
            bsonType: "object",
            properties: {
              id_electro: { bsonType: "int" },
              motivo: { bsonType: "string" }
            }
          }
        },
        generado_en: { bsonType: "date" }
      }
    }
  }
});

db.ventanas_calculadas.createIndex(
  { no_contrato: 1, cod_comercializadora: 1, fecha_calculo: -1 }
);
db.ventanas_calculadas.createIndex({ fecha_calculo: -1 });
db.ventanas_calculadas.createIndex({ id_cliente: 1, fecha_calculo: -1 });


// -----------------------------------------------------
// 2. PLANES_HORARIOS
// -----------------------------------------------------
db.createCollection("planes_horarios", {
  validator: {
    $jsonSchema: {
      bsonType: "object",
      required: ["no_contrato", "cod_comercializadora", "fecha_plan", "version", "items"],
      properties: {
        _id: { bsonType: "objectId" },
        ...IDENTIFICADORES,
        fecha_plan: { bsonType: "date" },
        version: { bsonType: "int" },
        algoritmo: { bsonType: "string", enum: ["voraz","lp","heuristico"] },
        items: {
          bsonType: "array",
          items: {
            bsonType: "object",
            required: ["id_electro", "hora_inicio", "hora_fin"],
            properties: {
              id_electro: { bsonType: "int" },
              nombre_electro: { bsonType: "string" },
              hora_inicio: { bsonType: "string" },
              hora_fin: { bsonType: "string" },
              potencia_w: { bsonType: "double" },
              conflictos_potencia: { bsonType: "array", items: { bsonType: "int" } }
            }
          }
        },
        conflictos_resueltos: { bsonType: "int" },
        generado_en: { bsonType: "date" }
      }
    }
  }
});

db.planes_horarios.createIndex(
  { no_contrato: 1, cod_comercializadora: 1, fecha_plan: -1, version: -1 },
  { unique: true }
);


// -----------------------------------------------------
// 3. DECISIONES_DETALLE
// -----------------------------------------------------
db.createCollection("decisiones_detalle", {
  validator: {
    $jsonSchema: {
      bsonType: "object",
      required: ["no_contrato", "cod_comercializadora", "id_decision", "id_recomendacion", "decision"],
      properties: {
        _id: { bsonType: "objectId" },
        ...IDENTIFICADORES,
        id_decision: { bsonType: "int" },
        id_recomendacion: { bsonType: "int" },
        id_electro: { bsonType: "int" },
        decision: { bsonType: "string", enum: ["aceptar","rechazar","ajustar"] },
        hora_ajustada: { bsonType: "string" },
        valor_ajustado_ahorro: { bsonType: "double" },
        motivo_rechazo: { bsonType: "string" },
        alternativas_descartadas: {
          bsonType: "array",
          items: {
            bsonType: "object",
            properties: {
              hora: { bsonType: "string" },
              ahorro_cop: { bsonType: "double" },
              motivo_descarte: { bsonType: "string" }
            }
          }
        },
        restricciones_aplicadas: {
          bsonType: "object",
          properties: {
            horario_no_interrupcion: { bsonType: "bool" },
            temperatura_preferida: { bsonType: "bool" },
            preferencia_explicita: { bsonType: "bool" }
          }
        },
        modelo_usado: { bsonType: "string" },
        usuario: { bsonType: "string" },
        sesion: { bsonType: "string" },
        creado_en: { bsonType: "date" }
      }
    }
  }
});

db.decisiones_detalle.createIndex(
  { no_contrato: 1, cod_comercializadora: 1, id_recomendacion: 1 },
  { unique: true }
);
db.decisiones_detalle.createIndex(
  { no_contrato: 1, cod_comercializadora: 1, creado_en: -1 }
);


// -----------------------------------------------------
// 4. MODELOS_OPTIMIZACION (sin identificadores de cliente)
// -----------------------------------------------------
db.createCollection("modelos_optimizacion", {
  validator: {
    $jsonSchema: {
      bsonType: "object",
      required: ["nombre", "version", "tipo"],
      properties: {
        _id: { bsonType: "objectId" },
        nombre: { bsonType: "string" },
        version: { bsonType: "string" },
        tipo: { bsonType: "string", enum: ["voraz","lp","heuristico","ml"] },
        hiperparametros: { bsonType: "object" },
        activo: { bsonType: "bool" },
        creado_en: { bsonType: "date" }
      }
    }
  }
});

db.modelos_optimizacion.createIndex({ nombre: 1, version: 1 }, { unique: true });
db.modelos_optimizacion.createIndex({ activo: 1 });

print("Colecciones de optimization-service (v2) creadas en harmoniwatts");