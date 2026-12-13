import asyncio
import json
import math
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pandas as pd
from loguru import logger

from app.config import settings
from app.services.cluster_metrics import (
    metricas_perfil,
    clasificar_perfil_negocio,
    consumo_mensual_kwh,
)
from app.services.cluster_characterization import _perfil_semanal_zscore, run_characterization

from app.services.consumption_client import ConsumptionClient
from app.core.exceptions import (
    ConsumptionServiceError,
    InsufficientHistoryError,
    ModelNotLoadedError,
    ParametroInvalidoError,
)

ARTIFACTS = Path(__file__).resolve().parents[1] / "model" / "artifacts"
DEFINICION_CONSUMO_MENSUAL = "consumo_mensual = kWh/h medio de la historia * 24 * 30.4"


def _normalizar_tabla(tabla: pd.DataFrame) -> pd.DataFrame:
    """Lleva la tabla de clústeres a los nombres y valores del contrato.

    - `consumo_mensual`: los parquets generados fuera del servicio lo guardan como
      `consumo_mensual_medio_kwh`.
    - `nivel_consumo`: siempre en minúscula (bajo / medio / alto).
    """
    df = tabla.copy()
    if "consumo_mensual_medio_kwh" in df and (
        "consumo_mensual" not in df or df["consumo_mensual"].isna().all()
    ):
        df["consumo_mensual"] = df["consumo_mensual_medio_kwh"]
    if "nivel_consumo" in df:
        df["nivel_consumo"] = df["nivel_consumo"].map(
            lambda v: v.strip().lower() if isinstance(v, str) else v
        )
    if "perfil_id" in df:
        df["perfil_id"] = pd.to_numeric(df["perfil_id"], errors="coerce").astype("Int64")
    return df


def _valor(v):
    """NaN/NA -> None; escalares numpy -> tipos nativos (serializables en JSON)."""
    if v is None or (not isinstance(v, (str, bytes)) and pd.isna(v)):
        return None
    return v.item() if isinstance(v, np.generic) else v


def _parse_fecha(valor: str | None, campo: str) -> pd.Timestamp | None:
    if valor is None:
        return None
    try:
        return pd.Timestamp(date.fromisoformat(valor) if len(valor) == 10 else datetime.fromisoformat(valor))
    except ValueError as e:
        raise ParametroInvalidoError(f"{campo} no es una fecha ISO válida: {valor!r}") from e


class ClusterService:
    def __init__(self, artifacts_dir: Path | None = None):
        self.consumption_client = ConsumptionClient()
        self.artifacts_dir = artifacts_dir or ARTIFACTS

    # ---------- utilidades de lectura ----------
    def _leer_json(self, nombre: str) -> dict:
        p = self.artifacts_dir / nombre
        if not p.exists():
            raise ModelNotLoadedError(f"No existe {p}")
        return json.loads(p.read_text(encoding="utf-8"))

    def _escribir_json(self, nombre: str, data: dict) -> None:
        (self.artifacts_dir / nombre).write_text(
            json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    def _leer_parquet(self) -> pd.DataFrame:
        p = self.artifacts_dir / "cluster_metrics.parquet"
        if not p.exists():
            raise ModelNotLoadedError(f"No existe {p}")
        return _normalizar_tabla(pd.read_parquet(p))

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
        if cinfo is None:
            raise ModelNotLoadedError(f"Clúster {c} no tiene centroide en cluster_centroids.json")

        serie = pd.Series(
            lecturas["kwh"].to_numpy(),
            index=pd.DatetimeIndex(lecturas["DATE_TIME"]),
        )

        prof = (serie.groupby(serie.index.dayofweek * 24 + serie.index.hour)
                      .mean().reindex(range(168)).values)
        metricas_m = metricas_perfil(prof, consumo_mensual=consumo_mensual_kwh(serie))

        z_medidor = _perfil_semanal_zscore(serie)
        dist = float(np.linalg.norm(z_medidor - np.asarray(cinfo["z"]))) if z_medidor is not None else None
        umbral = cinfo.get("drift_threshold_p95")
        drift = bool(dist is not None and umbral is not None and dist > umbral)

        fila = fila_cluster.iloc[0]
        return {
            "meter_no": meter_no,
            "cluster_id": int(c),
            "metricas_medidor": metricas_m,
            "metricas_cluster": {k: _valor(v) for k, v in fila.to_dict().items()},
            "perfil_negocio": self._perfil_negocio(fila, cinfo),
            "distancia_centroide": dist,
            "drift": drift,
        }

    @staticmethod
    def _perfil_negocio(fila: pd.Series, cinfo: dict) -> dict:
        """Perfil de negocio del clúster.

        La fuente es la misma fila del parquet que devuelve GET /clusters/metrics, para
        que ambos endpoints coincidan. Solo si el parquet no trae el perfil se usa
        cluster_centroids.json y, en último caso, las reglas de clasificar_perfil_negocio.
        """
        if _valor(fila.get("perfil_id")) is not None and _valor(fila.get("perfil_nombre")):
            perfil = {
                "perfil_id": int(fila["perfil_id"]),
                "perfil_nombre": str(fila["perfil_nombre"]),
                "recomendacion": _valor(fila.get("recomendacion")),
            }
        elif cinfo.get("perfil_negocio"):
            perfil = dict(cinfo["perfil_negocio"])
        else:
            perfil_id, perfil_nombre, recomendacion = clasificar_perfil_negocio(fila)
            perfil = {
                "perfil_id": perfil_id,
                "perfil_nombre": perfil_nombre,
                "recomendacion": recomendacion,
            }
        nivel = _valor(fila.get("nivel_consumo")) or perfil.get("nivel_consumo")
        if nivel:
            perfil["nivel_consumo"] = str(nivel).lower()
        return perfil

    # ---------- job de caracterización ----------
    async def caracterizar(
        self,
        persistir: bool = True,
        pct_drift: float = 95.0,
        min_miembros: int = 1,
        sector: str | None = None,
        cod_retail: str | None = None,
        fecha_desde: str | None = None,
        fecha_hasta: str | None = None,
    ) -> dict:
        """Recalcula la caracterización de los clústeres con el histórico actual.

        1. Descarga del consumption-service la historia horaria de cada medidor de
           `meta.json → labels` (ventana `fecha_desde`–`fecha_hasta`, o las últimas
           `CLUSTER_HISTORY_H` horas).
        2. Calcula el consumo mensual por medidor y los terciles sobre los medidores.
        3. Ejecuta `run_characterization` (métricas, nivel y perfil de negocio).
        4. Si `persistir`, sobrescribe cluster_metrics.parquet, cluster_centroids.json,
           resumen.json, terciles.json y descartados.json.

        No reentrena el agrupamiento: la asignación medidor -> clúster es la de meta.json.
        """
        if sector or cod_retail:
            # Los medidores en meta.json no tienen sector ni comercializador asociados.
            raise ParametroInvalidoError(
                "Los filtros 'sector' y 'cod_retail' aún no están soportados en la caracterización"
            )
        desde = _parse_fecha(fecha_desde, "fecha_desde")
        hasta = _parse_fecha(fecha_hasta, "fecha_hasta")
        if desde is not None and hasta is not None and desde >= hasta:
            raise ParametroInvalidoError("fecha_desde debe ser anterior a fecha_hasta")

        horas = settings.CLUSTER_HISTORY_H
        if desde is not None:
            horas = math.ceil((pd.Timestamp.now() - desde) / pd.Timedelta(hours=1)) + 24
            if horas <= 0:
                raise ParametroInvalidoError("fecha_desde no puede estar en el futuro")

        meta = self._leer_json("meta.json")
        labels = {str(m): int(c) for m, c in meta.get("labels", {}).items()}
        if not labels:
            raise ModelNotLoadedError("meta.json no tiene labels de clúster")

        historico, sin_datos, perfil_incompleto = await self._descargar_historico(
            list(labels), horas, desde, hasta
        )
        if not historico:
            raise ConsumptionServiceError(
                f"Ninguno de los {len(labels)} medidores tiene historia válida en la ventana pedida"
            )

        consumo = {m: consumo_mensual_kwh(s) for m, s in historico.items()}
        valores = [v for v in consumo.values() if v is not None]
        q33, q66 = (float(q) for q in np.quantile(valores, [1 / 3, 2 / 3]))

        # pandas/torch son síncronos: no bloquear el event loop
        res = await asyncio.to_thread(
            run_characterization,
            historico,
            consumo,
            self.artifacts_dir,
            persistir,
            pct_drift,
            min_miembros,
            (q33, q66),
        )
        tabla = res["tabla"]

        if persistir:
            self._persistir_auxiliares(tabla, labels, historico, sin_datos,
                                       perfil_incompleto, q33, q66, len(valores))

        logger.info(
            f"Caracterización: {len(historico)}/{len(labels)} medidores válidos, "
            f"{tabla.shape[0]} clústeres, persistir={persistir}"
        )
        return {
            "tabla": _normalizar_tabla(tabla) if not tabla.empty else tabla,
            "n_clusters": len(set(labels.values())),
            "parquet": "cluster_metrics.parquet" if persistir else None,
            "centroides": "cluster_centroids.json" if persistir else None,
        }

    async def _descargar_historico(
        self,
        medidores: list[str],
        horas: int,
        desde: pd.Timestamp | None,
        hasta: pd.Timestamp | None,
    ) -> tuple[dict[str, pd.Series], list[str], list[str]]:
        """Historia horaria por medidor, con concurrencia acotada.

        Returns: (historico válido, medidores sin datos, medidores con perfil incompleto)
        """
        sem = asyncio.Semaphore(settings.CLUSTER_CONCURRENCIA)

        async def uno(meter_no: str):
            async with sem:
                try:
                    df = await self.consumption_client.get_historia_horaria(meter_no, horas=horas)
                except ConsumptionServiceError as e:
                    logger.warning(f"Caracterización: sin historia para {meter_no}: {e}")
                    return meter_no, None
            if df is None or df.empty:
                return meter_no, None
            idx = pd.DatetimeIndex(pd.to_datetime(df["DATE_TIME"], errors="coerce"))
            if idx.tz is not None:
                idx = idx.tz_convert("America/Bogota").tz_localize(None)
            s = pd.Series(pd.to_numeric(df["kwh"], errors="coerce").to_numpy(), index=idx)
            s = s[s.index.notna()].dropna()
            s = s[~s.index.duplicated(keep="last")].sort_index()
            if desde is not None:
                s = s[s.index >= desde]
            if hasta is not None:
                s = s[s.index <= hasta]
            return meter_no, s

        resultados = await asyncio.gather(*(uno(m) for m in medidores))

        historico, sin_datos, perfil_incompleto = {}, [], []
        for meter_no, s in resultados:
            if s is None or len(s) < 168:
                sin_datos.append(meter_no)
            elif _perfil_semanal_zscore(s) is None:
                perfil_incompleto.append(meter_no)
            else:
                historico[meter_no] = s
        return historico, sin_datos, perfil_incompleto

    def _persistir_auxiliares(self, tabla, labels, historico, sin_datos,
                              perfil_incompleto, q33, q66, n_base) -> None:
        """Actualiza resumen.json, terciles.json y descartados.json para que los GET
        reflejen la misma corrida que el parquet."""
        perfiles = tabla["perfil_id"].astype(int).astype(str).value_counts().to_dict()
        niveles = tabla["nivel_consumo"].str.lower().value_counts().to_dict()
        self._escribir_json("terciles.json", {
            "q33": q33,
            "q66": q66,
            "n_base": n_base,
            "definicion": DEFINICION_CONSUMO_MENSUAL,
        })
        self._escribir_json("descartados.json", {
            "sin_datos": sorted(sin_datos),
            "perfil_incompleto": sorted(perfil_incompleto),
            "fuente": "consumption-service",
            "n_labels": len(labels),
            "n_descartados": len(sin_datos) + len(perfil_incompleto),
        })
        self._escribir_json("resumen.json", {
            "n_clusters": len(set(labels.values())),
            "n_con_metricas": int(tabla.shape[0]),
            "niveles": {k: int(v) for k, v in niveles.items()},
            "perfiles": {k: int(v) for k, v in perfiles.items()},
            "n_perfiles_distintos": len(perfiles),
            "n_medidores_validos": len(historico),
            "n_descartados": len(sin_datos) + len(perfil_incompleto),
            "generado_en": pd.Timestamp.now(tz="America/Bogota").isoformat(),
        })
