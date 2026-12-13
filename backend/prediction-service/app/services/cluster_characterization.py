# app/services/cluster_characterization.py  (esqueleto)
import json
from pathlib import Path
from collections import defaultdict

import joblib
import numpy as np
import pandas as pd
import torch


from app.services.cluster_metrics import (
    metricas_cluster,
    asignar_terciles,
    clasificar_perfil_negocio,
)

ARTIFACTS = Path(__file__).resolve().parents[1] / "model" / "artifacts"


# def run_characterization(historico: dict[str, pd.Series],
#                          consumo_mensual: dict[str, float] | None = None,
#                          out_dir: Path = ARTIFACTS) -> pd.DataFrame:
#     meta = json.load(open(out_dir / "meta.json"))
#     states = torch.load(out_dir / "states.pt", map_location="cpu")

#     # 1) centroides z-score por clúster (media de los pesos de la última capa no sirve;
#     #    usa los centroides que ya tengas o promedia perfiles de miembros)
#     centroides = _reconstruir_centroides(meta, states, historico)

#     # 2) métricas por clúster
#     filas = []
#     for c, miembros in meta["labels"].items():          # o el mapping clúster->miembros que uses
#         c = int(c)
#         m = metricas_cluster(
#             cluster_id=c,
#             perfil_centroide=centroides[c],
#             miembros=miembros,
#             historico=historico,
#             consumo_mensual_por_medidor=consumo_mensual,
#         )
#         if m is not None:
#             filas.append(m)
#     tabla = pd.DataFrame(filas)

#     # 3) terciles + perfil de negocio
#     tabla = asignar_terciles(tabla)
#     tabla[["perfil_id", "perfil_nombre", "recomendacion"]] = tabla.apply(
#         lambda r: pd.Series(clasificar_perfil_negocio(r)), axis=1
#     )

#     # 4) persistir
#     out_dir.mkdir(parents=True, exist_ok=True)
#     tabla.drop(columns=[c for c in tabla.columns if c.startswith("_")], errors="ignore") \
#          .to_parquet(out_dir / "cluster_metrics.parquet", index=False)
#     json.dump(_centroides_y_umbrales(centroides, tabla),
#               open(out_dir / "cluster_centroids.json", "w"), indent=2)
#     return tabla


def run_characterization(historico: dict[str, pd.Series],
                         consumo_mensual: dict[str, float] | None = None,
                         artifacts_dir: Path = ARTIFACTS,
                         persistir: bool = True,
                         pct_drift: float = 95.0,
                         min_miembros: int = 1,
                         cortes_terciles: tuple[float, float] | None = None) -> dict:
    """Calcula la caracterización por clúster a partir del histórico horario.

    Lee `meta.json` (labels medidor -> clúster) y `states.pt` de `artifacts_dir`.
    Si `persistir`, sobrescribe `cluster_metrics.parquet` y `cluster_centroids.json`.

    Returns:
        {"tabla": DataFrame (una fila por clúster), "centroides": dict JSON-serializable}
    """
    with open(artifacts_dir / "meta.json", encoding="utf-8") as f:
        meta = json.load(f)
    states = torch.load(artifacts_dir / "states.pt", map_location="cpu")

    centroides = _reconstruir_centroides(meta, states, historico, min_miembros=min_miembros)

    # Solo miembros con histórico: metricas_cluster indexa historico[m]
    miembros_por_cluster = defaultdict(list)
    for medidor, c in meta["labels"].items():
        if str(medidor) in historico:
            miembros_por_cluster[int(c)].append(str(medidor))

    filas = []
    for c, info in centroides.items():
        m = metricas_cluster(c, info, miembros_por_cluster.get(c, []),
                             historico, consumo_mensual, min_miembros=min_miembros)
        if m is not None:
            filas.append(m)

    tabla = pd.DataFrame(filas)

    if not tabla.empty:
        tabla = asignar_terciles(tabla, cortes=cortes_terciles)
    if not tabla.empty:
        # Única fuente de verdad del perfil de negocio: se guarda en el parquet
        # y en cluster_centroids.json, y los endpoints lo leen de ahí.
        tabla[["perfil_id", "perfil_nombre", "recomendacion"]] = tabla.apply(
            lambda r: pd.Series(clasificar_perfil_negocio(r)), axis=1
        )
        tabla["perfil_id"] = tabla["perfil_id"].astype(int)
        tabla.drop(columns=[c for c in tabla.columns if c.startswith("_")],
                   errors="ignore", inplace=True)

    centroides_json = _centroides_y_umbrales(centroides, tabla, meta, historico, pct=pct_drift)

    if persistir:
        if tabla.empty:
            raise ValueError("La caracterización no produjo métricas; no se sobrescriben los artefactos")
        tabla.to_parquet(artifacts_dir / "cluster_metrics.parquet", index=False)
        with open(artifacts_dir / "cluster_centroids.json", "w", encoding="utf-8") as f:
            json.dump(centroides_json, f, indent=2, ensure_ascii=False)

    return {"tabla": tabla, "centroides": centroides_json}



def _perfil_semanal_zscore(serie: pd.Series) -> np.ndarray | None:
    """Serie horaria -> vector 168 (dow*24+hora) en z-score, o None si falta historia."""
    prof = (serie.groupby(serie.index.dayofweek * 24 + serie.index.hour)
                  .mean()
                  .reindex(range(168)))
    if prof.isna().any():
        return None
    z = prof.values.astype(float)
    std = z.std()
    if std < 1e-9:
        return None
    return (z - z.mean()) / std


def _reconstruir_centroides(meta: dict,
                            states: dict,
                            historico: dict[str, pd.Series],
                            min_miembros: int = 1) -> dict[int, dict]:
    """Devuelve {cluster_id: {"z": np.ndarray(168), "mean": float, "std": float, "n": int}}.

    - "z": centroide en z-score (media de los perfiles z-score de los miembros).
    - "mean"/"std": media y desviación agregadas de los valores *crudos* (kWh) de los
      miembros, para poder desnormalizar en metricas_cluster.
    """
    # 1) invertir meta["labels"] (medidor -> clúster) a clúster -> [medidores]
    miembros_por_cluster: dict[int, list[str]] = defaultdict(list)
    for medidor, c in meta["labels"].items():
        miembros_por_cluster[int(c)].append(str(medidor))

    # 2) si no hay labels pero sí estados de clúster, al menos devolver los ids conocidos
    ids_cluster = set(miembros_por_cluster) | {int(c) for c in states.get("cluster", {})}

    centroides: dict[int, dict] = {}
    for c in sorted(ids_cluster):
        miembros = miembros_por_cluster.get(c, [])
        perfiles_z, valores_crudos = [], []

        for m in miembros:
            s = historico.get(m)
            if s is None or len(s) < 168:
                continue
            z = _perfil_semanal_zscore(s)
            if z is None:
                continue
            perfiles_z.append(z)
            valores_crudos.append(s.values.astype(float))

        if len(perfiles_z) < min_miembros:
            # fallback: centroide nulo, se omite luego en metricas_cluster
            continue

        z_stack = np.vstack(perfiles_z)                    # (n, 168)
        crudos  = np.concatenate(valores_crudos)           # (n*T,)

        centroides[c] = {
            "z":    z_stack.mean(axis=0),
            "mean": float(crudos.mean()),
            "std":  float(crudos.std()) if crudos.std() > 1e-9 else 1.0,
            "n":    len(perfiles_z),
        }
    return centroides



def _distancias_miembros(centroides: dict[int, dict],
                         meta: dict,
                         historico: dict[str, pd.Series]) -> dict[int, np.ndarray]:
    """Distancia euclídea (proxy de DTW) de cada miembro a su centroide z-score."""
    miembros_por_cluster: dict[int, list[str]] = defaultdict(list)
    for medidor, c in meta["labels"].items():
        miembros_por_cluster[int(c)].append(str(medidor))

    out: dict[int, np.ndarray] = {}
    for c, info in centroides.items():
        dists = []
        for m in miembros_por_cluster.get(c, []):
            s = historico.get(m)
            if s is None or len(s) < 168:
                continue
            z = _perfil_semanal_zscore(s)
            if z is None:
                continue
            dists.append(float(np.linalg.norm(z - info["z"])))
        out[c] = np.asarray(dists, dtype=float)
    return out


def _centroides_y_umbrales(centroides: dict[int, dict],
                           tabla: pd.DataFrame,
                           meta: dict,
                           historico: dict[str, pd.Series],
                           pct: float = 95.0) -> dict:
    """JSON serializable con centroides z-score y umbrales de drift por clúster."""
    dists = _distancias_miembros(centroides, meta, historico)

    perfiles_negocio = {}
    if not tabla.empty:
        for _, r in tabla.iterrows():
            perfiles_negocio[str(int(r["cluster_id"]))] = {
                "perfil_id":      int(r["perfil_id"]),
                "perfil_nombre":  str(r["perfil_nombre"]),
                "recomendacion":  str(r["recomendacion"]),
                "nivel_consumo":  str(r.get("nivel_consumo", "")),
            }

    clusters_json = {}
    for c, info in centroides.items():
        d = dists.get(c, np.array([]))
        umbral = float(np.percentile(d, pct)) if d.size >= 2 else None
        clusters_json[str(c)] = {
            "z":                    [float(x) for x in info["z"]],
            "mean":                 info["mean"],
            "std":                  info["std"],
            "n_miembros":           int(info["n"]),
            "drift_threshold_p95":  umbral,
            "perfil_negocio":       perfiles_negocio.get(str(c)),
        }

    return {
        "version":       1,
        "feature":       "perfil_semanal_zscore_168",
        "pct_umbral":   pct,
        "fallback_cluster": int(meta.get("fallback_cluster", 0)),
        "clusters":     clusters_json,
    }