from pathlib import Path
import json
import numpy as np
import pandas as pd
from loguru import logger

from app.services.cluster_metrics import metricas_perfil, clasificar_perfil_negocio
from app.services.cluster_characterization import _perfil_semanal_zscore

from app.services.consumption_client import ConsumptionClient
from app.core.exceptions import InsufficientHistoryError, ModelNotLoadedError

ARTIFACTS = Path(__file__).resolve().parents[1] / "model" / "artifacts"


class ClusterService:
    def __init__(self, artifacts_dir: Path | None = None):
        self.consumption_client = ConsumptionClient()
        self.artifacts_dir = artifacts_dir or ARTIFACTS

    # ---------- utilidades de lectura ----------
    def _leer_json(self, nombre: str) -> dict:
        p = self.artifacts_dir / nombre
        if not p.exists():
            raise ModelNotLoadedError(f"No existe {p}")
        return json.loads(p.read_text())

    def _leer_parquet(self) -> pd.DataFrame:
        p = self.artifacts_dir / "cluster_metrics.parquet"
        if not p.exists():
            raise ModelNotLoadedError(f"No existe {p}")
        return pd.read_parquet(p)

    # ---------- API pública ----------
    def leer_metrics(self) -> pd.DataFrame:
        """Tabla de caracterización por clúster (una fila por clúster)."""
        return self._leer_parquet()

    def leer_centroides(self) -> dict:
        return self._leer_json("cluster_centroids.json")

    def leer_terciles(self) -> dict:
        return self._leer_json("terciles.json")

    def leer_resumen(self) -> dict:
        return self._leer_json("resumen.json")

    def leer_descartados(self) -> dict:
        return self._leer_json("descartados.json")

    async def metricas_contrato(self, no_contrato: str, cod_retail: str) -> dict:
        """Métricas de un medidor + su clúster + distancia/drift. O(1)."""
        meta = self._leer_json("meta.json")              # labels
        centroides = self.leer_centroides()
        tabla = self._leer_parquet()

        meter_no, lecturas = await self.consumption_client.get_historia_horaria_contrato(
            no_contrato, cod_retail, horas=604
        )
        meter_no = str(meter_no)
        if lecturas.empty or len(lecturas) < 168:
            raise InsufficientHistoryError(f"{no_contrato}/{cod_retail}", len(lecturas))

        c = meta.get("labels", {}).get(meter_no)
        if c is None:
            raise KeyError(
                f"Medidor {meter_no} asociado al contrato {no_contrato}/{cod_retail} "
                "no está en meta['labels']"
            )

        fila_cluster = tabla[tabla["cluster_id"] == int(c)]
        if fila_cluster.empty:
            raise ModelNotLoadedError(f"Clúster {c} no tiene métricas en cluster_metrics.parquet")

        cinfo = centroides["clusters"].get(str(c))
        # logger.debug(f"Medidor {meter_no} -> clúster {c}, centroides: {cinfo}")
        if cinfo is None:
            raise ModelNotLoadedError(f"Clúster {c} no tiene centroide en cluster_centroids.json")

        serie = pd.Series(
            lecturas["kwh"].to_numpy(),
            index=pd.DatetimeIndex(lecturas["DATE_TIME"]),
        )


        prof = (serie.groupby(serie.index.dayofweek * 24 + serie.index.hour)
                      .mean().reindex(range(168)).values)
        metricas_m = metricas_perfil(prof)

        z_medidor = _perfil_semanal_zscore(serie)
        dist = float(np.linalg.norm(z_medidor - np.asarray(cinfo["z"]))) if z_medidor is not None else None
        umbral = cinfo.get("drift_threshold_p95")
        drift = bool(dist is not None and umbral is not None and dist > umbral)
        perfil_negocio = cinfo.get("perfil_negocio")
        if perfil_negocio is None:
            fila = fila_cluster.iloc[0]
            perfil_id, perfil_nombre, recomendacion = clasificar_perfil_negocio(fila)
            perfil_negocio = {
                "perfil_id": perfil_id,
                "perfil_nombre": perfil_nombre,
                "recomendacion": recomendacion,
            }
            if "nivel_consumo" in fila and pd.notna(fila["nivel_consumo"]):
                perfil_negocio["nivel_consumo"] = fila["nivel_consumo"]

        return {
            "meter_no": meter_no,
            "cluster_id": int(c),
            "metricas_medidor": metricas_m,
            "metricas_cluster": fila_cluster.iloc[0].to_dict(),
            "perfil_negocio": perfil_negocio,
            "distancia_centroide": dist,
            "drift": drift,
        }