from fastapi import APIRouter, Depends, HTTPException
from loguru import logger
import pandas as pd

from app.services.cluster_service import ClusterService
from app.models.schemas.cluster_schemas import (
    ClusterCharacterizationRequest,
    ClusterCharacterizationResponse,
    ClusterMetricsItem,
    ClusterCentroidsResponse,
    MeterClusterMetricsResponse
)
from app.core.exceptions import (
    ConsumptionServiceError,
    InsufficientHistoryError,
    ModelNotLoadedError,
    ParametroInvalidoError,
)


router = APIRouter(prefix="/clusters", tags=["Cluster Characterization"])


def get_cluster_service() -> ClusterService:
    return ClusterService()


def _tabla_a_items(tabla) -> list[ClusterMetricsItem]:
    items = []
    for _, r in tabla.iterrows():
        items.append(ClusterMetricsItem(
            **{k: (None if pd.isna(v) else v)
               for k, v in r.items() if k in ClusterMetricsItem.model_fields}
        ))
    return items


def _leer_artefacto(lector):
    """Lee un artefacto JSON: 503 si no existe, 500 ante otro error."""
    try:
        return lector()
    except ModelNotLoadedError as e:
        raise HTTPException(503, str(e))
    except Exception as e:
        logger.error(f"Error leyendo artefacto de clústeres: {e}")
        raise HTTPException(500, "Error interno del servicio")


@router.get("/terciles")
async def get_terciles(service: ClusterService = Depends(get_cluster_service)):
    """Cortes q33/q66 del consumo mensual (kWh/mes) usados para nivel_consumo."""
    return _leer_artefacto(service.leer_terciles)

@router.get("/resumen")
async def get_resumen(service: ClusterService = Depends(get_cluster_service)):
    """Resumen de la última caracterización (clústeres, niveles, perfiles)."""
    return _leer_artefacto(service.leer_resumen)

@router.get("/descartados")
async def get_descartados(service: ClusterService = Depends(get_cluster_service)):
    """Medidores excluidos de la última caracterización."""
    return _leer_artefacto(service.leer_descartados)


# =====================================================
# GET /clusters/metrics
# Caracterización en solo lectura: devuelve la tabla persistida, sin recalcular.
# =====================================================
@router.get("/metrics", response_model=ClusterCharacterizationResponse)
async def get_cluster_metrics(
    service: ClusterService = Depends(get_cluster_service),
):
    """Devuelve la caracterización por clúster persistida (cluster_metrics.parquet)."""
    try:
        tabla = service.leer_metrics()
        resumen = service.leer_resumen()
        return ClusterCharacterizationResponse(
            n_clusters=int(resumen.get("n_clusters", tabla.shape[0])),
            n_clusters_con_metricas=int(tabla.shape[0]),
            escrita=False,
            ruta_parquet="cluster_metrics.parquet",
            ruta_centroides="cluster_centroids.json",
            clusters=_tabla_a_items(tabla),
        )
    except ModelNotLoadedError as e:
        raise HTTPException(503, str(e))
    except Exception as e:
        logger.error(f"Error inesperado en /clusters/metrics: {e}")
        raise HTTPException(500, "Error interno del servicio")


# =====================================================
# GET /clusters/metrics/{no_contrato}/{cod_retail}
# Devuelve las métricas del medidor asociado al contrato y comercializador.
# =====================================================
@router.get("/metrics/{no_contrato}/{cod_retail}", response_model=MeterClusterMetricsResponse)
async def get_meter_metrics(
    no_contrato: str,
    cod_retail: str,
    service: ClusterService = Depends(get_cluster_service),
):
    """Devuelve las métricas del medidor asociado al contrato y comercializador."""
   
    try:
        return await service.metricas_contrato(no_contrato, cod_retail)
    except KeyError as e:
        raise HTTPException(404, str(e))
    except InsufficientHistoryError as e:
        raise HTTPException(404, str(e))
    except ModelNotLoadedError as e:
        raise HTTPException(503, str(e))
    except Exception as e:
        logger.error(
            f"Error inesperado en /clusters/metrics/{no_contrato}/{cod_retail}: {e}"
        )
        raise HTTPException(500, "Error interno del servicio")




# =====================================================
# PUT /clusters/characterize
# Ejecuta el job de caracterización y PERSISTE tabla + centroides/umbrales de drift.
# PUT porque es idempotente sobre los artefactos (mismo input -> mismo output).
# =====================================================
@router.put("/characterize", response_model=ClusterCharacterizationResponse)
async def characterize_clusters(
    body: ClusterCharacterizationRequest,
    service: ClusterService = Depends(get_cluster_service),
):
    """Recalcula las métricas por clúster con el histórico actual del consumption-service.

    Con `persistir=true` sobrescribe `cluster_metrics.parquet`, `cluster_centroids.json`,
    `resumen.json`, `terciles.json` y `descartados.json` en `app/model/artifacts`.
    No reentrena el agrupamiento: usa la asignación medidor -> clúster de `meta.json`."""
    try:
        res = await service.caracterizar(
            persistir=body.persistir,
            pct_drift=body.pct_drift,
            min_miembros=body.min_miembros,
            sector=body.sector,
            cod_retail=body.cod_retail,
            fecha_desde=body.fecha_desde,
            fecha_hasta=body.fecha_hasta,
        )
        tabla = res["tabla"]
        return ClusterCharacterizationResponse(
            n_clusters=res["n_clusters"],
            n_clusters_con_metricas=int(tabla.shape[0]),
            escrita=body.persistir,
            ruta_parquet=res["parquet"],
            ruta_centroides=res["centroides"],
            clusters=_tabla_a_items(tabla),
        )
    except (ParametroInvalidoError, ValueError) as e:
        raise HTTPException(422, str(e))
    except ConsumptionServiceError as e:
        raise HTTPException(502, str(e))
    except ModelNotLoadedError as e:
        raise HTTPException(503, str(e))
    except Exception as e:
        logger.exception(f"Error inesperado en PUT /clusters/characterize: {e}")
        raise HTTPException(500, "Error interno del servicio")


# =====================================================
# GET /clusters/centroids
# Artefacto que consume la inferencia para drift (cluster_centroids.json).
# =====================================================
@router.get("/centroids", response_model=ClusterCentroidsResponse)
async def get_cluster_centroids(
    service: ClusterService = Depends(get_cluster_service),
):
    """Devuelve el JSON de centroides z-score + umbrales de drift por clúster."""
    try:
        data = service.leer_centroides()
        return ClusterCentroidsResponse(
            version=data.get("version", 1),
            feature=data.get("feature", "perfil_semanal_zscore_168"),
            pct_umbral=data.get("pct_umbral", 95.0),
            fallback_cluster=data.get("fallback_cluster", 0),
            ruta="app/model/artifacts/cluster_centroids.json",
            clusters=data.get("clusters", {}),
        )
    except ModelNotLoadedError as e:
        raise HTTPException(503, str(e))
    except Exception as e:
        logger.error(f"Error inesperado en /clusters/centroids: {e}")
        raise HTTPException(500, "Error interno del servicio")
