from pathlib import Path
import json
from loguru import logger

from app.services.cluster_characterization import run_characterization
from app.core.exceptions import InsufficientHistoryError, ModelNotLoadedError


class ClusterService:
    def __init__(self):
        # Reutiliza el loader de medidores/histórico que ya use PredictionService
        # (inyéctalo si tu proyecto lo tiene; aquí se deja como punto de extensión).
        from app.services.prediction_service import PredictionService
        self._pred = PredictionService()

    async def _cargar_historico(self, sector=None, cod_retail=None,
                                fecha_desde=None, fecha_hasta=None):
        """Devuelve (historico: dict[str, pd.Series], consumo_mensual: dict[str,float])."""
        # TODO: sustituir por la consulta real (DB / parquet / API) que ya use PredictionService.
        historico, consumo = await self._pred.cargar_historico_batch(
            sector=sector, cod_retail=cod_retail,
            fecha_desde=fecha_desde, fecha_hasta=fecha_hasta,
        )
        if not historico:
            raise InsufficientHistoryError("No hay histórico suficiente para caracterizar clústeres")
        return historico, consumo

    async def caracterizar(self, *, persistir=True, pct_drift=95.0, min_miembros=1,
                           sector=None, cod_retail=None,
                           fecha_desde=None, fecha_hasta=None):
        historico, consumo = await self._cargar_historico(
            sector, cod_retail, fecha_desde, fecha_hasta)

        out_dir = Path("app/model/artifacts") if persistir else Path("/tmp/harmoniwatts_artifacts")
        out_dir.mkdir(parents=True, exist_ok=True)

        try:
            tabla = run_characterization(
                historico=historico,
                consumo_mensual=consumo,
                out_dir=out_dir,
                pct_drift=pct_drift,
                min_miembros=min_miembros,
            )
        except FileNotFoundError as e:
            raise ModelNotLoadedError(f"Faltan artefactos del modelo: {e}")

        if tabla is None or tabla.empty:
            raise InsufficientHistoryError("No se pudo calcular métricas: clústeres sin miembros válidos")

        return {
            "tabla": tabla,
            "n_clusters": int(tabla.shape[0]),
            "parquet": str(out_dir / "cluster_metrics.parquet") if persistir else None,
            "centroides": str(out_dir / "cluster_centroids.json") if persistir else None,
        }

    def leer_centroides(self, out_dir: Path | None = None) -> dict:
        p = (out_dir or Path("app/model/artifacts")) / "cluster_centroids.json"
        if not p.exists():
            raise ModelNotLoadedError(f"No existe {p}")
        return json.loads(p.read_text())