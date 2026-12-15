workspace "HarmoniWatts" "Sistema de Predicción y Análisis de Consumo Energético" {

    model {
        # Actores Externos
        user = person "Usuario Residencial" "Propietario/arrendatario que monitorea su consumo"
        utility = person "Empresa Energética" "Proveedor de energía eléctrica"
        iot_device = person "Dispositivo IoT" "Medidor inteligente/Sensor de consumo"
        tariff_provider = softwareSystem "Comercializador de Tarifas" "Sistema externo de gestión de tarifas energéticas dinámicas"

        # Sistema Principal
        harmoniwatts = softwareSystem "HarmoniWatts" "Sistema inteligente de análisis y predicción de consumo energético" {

            # Frontend
            web = container "Frontend Web" "Angular SPA" "TypeScript/Angular" "Web Browser"

            # Backend - Microservicios
            consumption_api = container "Consumption Service" "Ingesta y almacenamiento de datos de consumo" "Python/FastAPI" {
                api_routes = component "API Routes" "Endpoints REST" "FastAPI Router"
                data_service = component "Data Service" "Lógica de ingesta" "FastAPI Service"
                mongo_driver = component "MongoDB Driver" "Acceso a MongoDB" "Motor"
                sync_service = component "Sync Service" "Sincronización horaria de lecturas" "FastAPI Service"
            }

            insights_api = container "Insights Service" "Agregación y análisis de datos" "Node.js/Express" {
                dashboard_routes = component "Dashboard Routes" "Endpoints de dashboards" "Express Router"
                insights_service = component "Insights Service" "Lógica de análisis" "Express Service"
                consumption_client = component "Consumption Client" "Cliente HTTP" "Axios"
                prediction_client = component "Prediction Client" "Cliente HTTP" "Axios"
                optimization_client = component "Optimization Client" "Cliente HTTP" "Axios"
            }

            houses_api = container "Vivienda API" "Gestión de viviendas y usuarios" "Java/Spring Boot" {
                houses_controller = component "Houses Controller" "Endpoints de viviendas" "Spring Controller"
                houses_service = component "Houses Service" "Lógica de negocio" "Spring Service"
                houses_repo = component "Houses Repository" "Acceso a datos" "Spring JPA"
            }

            appliances_api = container "Electrodomésticos API" "Gestión y predicción de dispositivos" "Java/Spring Boot" {
                appliances_controller = component "Appliances Controller" "Endpoints de dispositivos" "Spring Controller"
                appliances_service = component "Appliances Service" "Lógica de predicción" "Spring Service"
                appliances_repo = component "Appliances Repository" "Acceso a datos" "Spring JPA"
            }

            prediction_api = container "Prediction Service" "Predicción de consumo con IA" "Python/FastAPI" {
                ml_model = component "ML Model" "Modelo de Machine Learning" "PyTorch/MLflow"
                prediction_routes = component "Prediction Routes" "Endpoints de predicción" "FastAPI Router"
                data_aggregator = component "Data Aggregator" "Agregación de datos históricos" "Python Service"
                history_client = component "Consumption Client" "Cliente HTTP" "httpx"
                prediction_repo = component "Prediction Repository" "Acceso a datos de predicciones" "Motor"
            }

            tariff_api = container "Tariff Service" "Extracción, persistencia y consulta de tarifas energéticas" "Python/FastAPI" {
                tariff_routes = component "Tariff Routes" "Endpoints de tarifas" "FastAPI Router"
                tariff_service = component "Tariff Service" "Tarifas vigentes, históricas y estimación" "FastAPI Service"
                tariff_extraction = component "Extraction Service" "Descarga y lectura de las tarifas publicadas" "pdfplumber"
                tariff_repo = component "Tariff Repository" "Acceso a datos de tarifas" "SQLAlchemy"
            }

            optimization_api = container "Optimization Service" "Ventanas de oportunidad y recomendaciones de horario" "Python/FastAPI" {
                opportunity_routes = component "Opportunity Routes" "Ranking de oportunidades de la vivienda del usuario" "FastAPI Router"
                contract_routes = component "Contract Routes" "Recomendaciones, decisiones, plan y períodos críticos por contrato" "FastAPI Router"
                daily_job = component "Daily Job" "Recálculo diario de ventanas (05:00)" "Asyncio Task"
                windows_service = component "Windows Service" "Reúne confort, consumo estimado, tarifas y demanda" "FastAPI Service"
                decisions_service = component "Recommendations & Decisions Service" "Recomendaciones y decisiones del usuario" "FastAPI Service"
                windows_engine = component "Windows Engine" "Busca la hora más económica respetando el confort" "Python Module"
                http_clients = component "HTTP Clients" "Clientes de vivienda, electrodomésticos, tarifas y predicción" "httpx"
                optimization_repo = component "Optimization Repository" "Acceso a datos de ventanas y recomendaciones" "SQLAlchemy"
                optimization_mongo = component "MongoDB Repository" "Detalle de cálculos y decisiones" "Motor"
            }

            # Bases de Datos
            mongodb = container "MongoDB" "Base de datos NoSQL" "MongoDB" "Database" {
                consumption_collection = component "Consumption Collection" "Documentos de consumo" "MongoDB Collection"
                daily_summaries = component "Daily Summaries" "Resúmenes diarios" "MongoDB Collection"
            }

            postgresql = container "PostgreSQL" "Base de datos relacional" "PostgreSQL" "Database" {
                households_table = component "Households Table" "Datos de viviendas" "PostgreSQL Table"
                appliances_table = component "Appliances Table" "Datos de electrodomésticos" "PostgreSQL Table"
                users_table = component "Users Table" "Datos de usuarios" "PostgreSQL Table"
            }

            # Autenticación
            keycloak = container "Keycloak" "SSO y gestión de identidades" "Keycloak" "Identity Provider"
        }

        # Relaciones de Usuario
        user -> web "Usa"
        user -> utility "Paga servicios"
        iot_device -> utility "Envía lecturas de consumo (contador inteligente)"
        utility -> consumption_api "Proporciona datos históricos de consumo"
        tariff_provider -> tariff_extraction "Publica las tarifas energéticas"

        # Relaciones Frontend-Backend
        web -> consumption_api "GET /api/v1/consumption"
        web -> insights_api "GET /api/v1/dashboard"
        web -> houses_api "API de viviendas"
        web -> appliances_api "API de dispositivos"
        web -> opportunity_routes "Ventanas de oportunidad"
        web -> keycloak "Autentica usuario"

        # Relaciones entre Microservicios
        insights_api -> consumption_api "Consulta datos históricos"
        insights_api -> prediction_api "Solicita predicciones"
        optimization_client -> opportunity_routes "Consulta ventanas de oportunidad"
        appliances_api -> prediction_api "Predicción por dispositivo"
        appliances_api -> consumption_api "Datos históricos"
        consumption_api -> keycloak "Valida JWT tokens"
        houses_api -> keycloak "Valida JWT tokens"

        # Relaciones con Bases de Datos
        consumption_api -> mongodb "Lee/escribe datos de consumo"
        houses_api -> postgresql "Lee/escribe datos de viviendas"
        appliances_api -> postgresql "Lee/escribe datos de dispositivos"
        optimization_repo -> postgresql "Lee/escribe ventanas y recomendaciones"
        optimization_mongo -> mongodb "Guarda detalle de cálculos"

        # Relaciones internas de Consumption Service
        api_routes -> data_service "Procesa requests"
        data_service -> mongo_driver "Accede a datos"
        api_routes -> sync_service "Solicita sincronización"
        sync_service -> mongo_driver "Guarda lecturas"

        # Relaciones internas de Insights Service
        dashboard_routes -> insights_service "Procesa requests"
        insights_service -> consumption_client "Consulta consumo"
        insights_service -> prediction_client "Solicita predicciones"
        insights_service -> optimization_client "Consulta oportunidades"

        # Relaciones internas de Tariff Service
        tariff_routes -> tariff_service "Procesa requests"
        tariff_routes -> tariff_extraction "Solicita extracción"
        tariff_service -> tariff_repo "Accede a datos"
        tariff_extraction -> tariff_repo "Guarda tarifas"

        # Relaciones internas de Prediction Service
        prediction_routes -> data_aggregator "Procesa requests"
        data_aggregator -> ml_model "Solicita predicción"
        data_aggregator -> prediction_repo "Guarda predicción"
        data_aggregator -> history_client "Consulta historia"
        history_client -> consumption_api "Consulta historia horaria"
        prediction_repo -> mongodb "Lee/escribe predicciones"

        # Relaciones internas de Optimization Service
        opportunity_routes -> windows_service "Solicita el ranking"
        contract_routes -> windows_service "Consulta y recalcula"
        contract_routes -> decisions_service "Registra decisiones"
        daily_job -> windows_service "Recalcula ventanas"
        daily_job -> decisions_service "Genera recomendaciones"
        windows_service -> windows_engine "Calcula ventanas"
        windows_service -> http_clients "Consulta datos"
        windows_service -> optimization_repo "Guarda ventanas"
        windows_service -> optimization_mongo "Guarda detalle"
        decisions_service -> optimization_repo "Lee/escribe"
        decisions_service -> optimization_mongo "Guarda detalle"
        http_clients -> houses_api "Vivienda y confort"
        http_clients -> appliances_api "Consumo estimado por dispositivo"
        http_clients -> tariff_api "Tarifas por hora"
        http_clients -> prediction_api "Demanda prevista por hora"

        # Relaciones internas de Bases de Datos
        mongo_driver -> consumption_collection "Lee/escribe"
        mongo_driver -> daily_summaries "Lee/escribe"
        houses_repo -> households_table "Lee/escribe"
        appliances_repo -> appliances_table "Lee/escribe"
        tariff_repo -> postgresql "Lee/escribe tarifas por hora"
    }

    views {
        systemContext harmoniwatts {
            include *
            autoLayout
        }

        container harmoniwatts {
            include *
            include user utility iot_device tariff_provider
            autoLayout
        }

        component consumption_api {
            include *
            autoLayout
        }

        component insights_api {
            include *
            autoLayout
        }

        component houses_api {
            include *
            autoLayout
        }

        component appliances_api {
            include *
            autoLayout
        }

        component prediction_api {
            include *
            autoLayout
        }

        component tariff_api {
            include *
            autoLayout
        }

        component optimization_api {
            include *
            autoLayout
        }

        styles {
            element "Software System" {
                background #1168bd
                color #ffffff
            }
            element "Container" {
                background #438dd5
                color #ffffff
            }
            element "Component" {
                background #85BBF0
                color #000000
            }
            element "Person" {
                background #08427b
                color #ffffff
                fontSize 22
                shape Box
            }
            element "Database" {
                shape Cylinder
            }
            element "Identity Provider" {
                background #f97316
            }
        }
    }

    configuration {
        scope softwareSystem
    }
}
