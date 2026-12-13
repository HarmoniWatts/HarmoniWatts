from typing import Optional
from pydantic import BaseModel, Field


class MeterClusterMetricsResponse(BaseModel):
    meter_no: str
    cluster_id: int
    metricas_medidor: dict
    metricas_cluster: dict
    perfil_negocio: Optional[dict] = None
    distancia_centroide: Optional[float] = None
    drift: Optional[bool] = None


class ClusterMetricsItem(BaseModel):
    cluster_id: int
    n_miembros: int
    coc_dia_noche: float
    coc_habil_finde: float
    hora_pico: int = Field(..., ge=0, le=23)
    factor_carga: float
    media_kwh: float
    max_kwh: float
    consumo_mensual: Optional[float] = None
    nivel_consumo: Optional[str] = None          # bajo / medio / alto
    perfil_id: Optional[int] = None
    perfil_nombre: Optional[str] = None
    recomendacion: Optional[str] = None
    # estadísticos de miembros (opcionales, presentes si hay >=1 miembro con historia)
    coc_dia_noche_p50_miembros: Optional[float] = None
    coc_dia_noche_iqr_miembros: Optional[float] = None
    coc_habil_finde_p50_miembros: Optional[float] = None
    coc_habil_finde_iqr_miembros: Optional[float] = None
    factor_carga_p50_miembros: Optional[float] = None
    factor_carga_iqr_miembros: Optional[float] = None
    media_kwh_p50_miembros: Optional[float] = None
    media_kwh_iqr_miembros: Optional[float] = None
    hora_pico_moda_miembros: Optional[int] = None


class ClusterCharacterizationResponse(BaseModel):
    n_clusters: int
    n_clusters_con_metricas: int
    escrita: bool
    ruta_parquet: Optional[str] = None
    ruta_centroides: Optional[str] = None
    clusters: list[ClusterMetricsItem]


class ClusterCharacterizationRequest(BaseModel):
    """Cuerpo del PUT: parámetros del job batch."""
    persistir: bool = True
    pct_drift: float = Field(95.0, ge=50, le=99.9)
    min_miembros: int = Field(1, ge=1)
    sector: Optional[str] = Field(
        None, description="Filtro opcional de sector (residencial/industrial/...)")
    cod_retail: Optional[str] = None
    fecha_desde: Optional[str] = Field(None, description="ISO date; ventana de histórico")
    fecha_hasta: Optional[str] = None


class ClusterCentroidsResponse(BaseModel):
    version: int
    feature: str
    pct_umbral: float
    fallback_cluster: int
    ruta: str
    clusters: dict