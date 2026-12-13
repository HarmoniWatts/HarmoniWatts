import numpy as np
import pandas as pd

HORAS_DIA   = list(range(8, 19))    # 08–18 h inclusive (11 h)
HORAS_NOCHE = [22, 23, 0, 1, 2, 3, 4, 5, 6]  # 22–06 h
DIAS_HABIL  = [0, 1, 2, 3, 4]       # lunes a viernes
DIAS_FINDE  = [5, 6]                # sábado y domingo
HORAS_MES   = 24 * 30.4             # kWh/h medio -> kWh/mes (misma definición que terciles.json)
NIVELES     = ("bajo", "medio", "alto")


def consumo_mensual_kwh(serie: pd.Series) -> float | None:
    """Consumo mensual estimado (kWh/mes) = kWh/h medio de la historia * 24 * 30.4."""
    vals = pd.to_numeric(serie, errors="coerce").dropna()
    if vals.empty:
        return None
    return float(vals.mean() * HORAS_MES)


def perfil_a_matriz(perfil_168):
    """Vector 168 -> matriz (7 días x 24 h)."""
    return np.asarray(perfil_168, dtype=float).reshape(7, 24)


def metricas_perfil(perfil_168, consumo_mensual=None):
    """Calcula las 5 métricas sobre un perfil horario-semanal (168 valores)."""
    M = perfil_a_matriz(perfil_168)                     # (7, 24)
    M = np.clip(M, 0, None)

    # --- 1) Cociente día / noche ---
    dia   = M[:, HORAS_DIA].mean()
    noche = M[:, HORAS_NOCHE].mean()
    coc_dia_noche = dia / noche if noche > 1e-9 else np.inf

    # --- 2) Cociente días hábiles / fin de semana ---
    habil = M[DIAS_HABIL, :].mean()
    finde = M[DIAS_FINDE, :].mean()
    coc_habil_finde = habil / finde if finde > 1e-9 else np.inf

    # --- 3) Hora del pico (promediando los 7 días) ---
    perfil_diario = M.mean(axis=0)                      # (24,)
    hora_pico = int(np.argmax(perfil_diario))

    # --- 4) Factor de carga ---
    media  = M.mean()
    maximo = M.max()
    factor_carga = media / maximo if maximo > 1e-9 else 0.0

    # --- 5) Nivel de consumo (se completa a nivel de conjunto, ver abajo) ---
    return {
        "coc_dia_noche":   float(coc_dia_noche),
        "coc_habil_finde": float(coc_habil_finde),
        "hora_pico":       hora_pico,
        "factor_carga":    float(factor_carga),
        "media_kwh":       float(media),
        "max_kwh":         float(maximo),
        "consumo_mensual": consumo_mensual,
    }
    
# def metricas_cluster(cluster_id, perfil_centroide, miembros, historico,
#                      consumo_mensual_por_medidor=None, min_miembros=1):
#     """Calcula métricas del centroide y estadísticos de los miembros reales."""
#     if len(miembros) < min_miembros:
#         return None

#     # Centroide en kWh (si el centroide está normalizado, reescalar con la media de los miembros)
#     centro = np.asarray(perfil_centroide, dtype=float)
#     if np.isclose(centro.mean(), 0.0) or centro.std() < 1e-6:
#         # centroide z-score: desnormalizar con media/std agregadas de los miembros
#         all_vals = np.concatenate([historico[m].values for m in miembros])
#         centro = centro * all_vals.std() + all_vals.mean()
#     centro = np.clip(centro, 0, None)

#     cons_cluster = None
#     if consumo_mensual_por_medidor:
#         cons_cluster = float(np.mean([consumo_mensual_por_medidor.get(m, np.nan)
#                                       for m in miembros]))

#     res = metricas_perfil(centro, consumo_mensual=cons_cluster)
#     res["cluster_id"] = int(cluster_id)
#     res["n_miembros"] = len(miembros)

#     # --- Métricas por miembro (para detectar dispersión y anomalías) ---
#     met_miembros = []
#     for m in miembros:
#         s = historico[m]
#         prof = (s.groupby(s.index.dayofweek * 24 + s.index.hour)
#                   .mean().reindex(range(168)).values)
#         if np.isnan(prof).any():
#             continue
#         mm = metricas_perfil(prof, consumo_mensual_por_medidor.get(m) if consumo_mensual_por_medidor else None)
#         mm["METER_NO"] = m
#         met_miembros.append(mm)

#     if met_miembros:
#         df_m = pd.DataFrame(met_miembros)
#         for k in ["coc_dia_noche", "coc_habil_finde", "factor_carga", "media_kwh"]:
#             res[f"{k}_p50_miembros"] = float(df_m[k].median())
#             res[f"{k}_iqr_miembros"] = float(df_m[k].quantile(.75) - df_m[k].quantile(.25))
#         res["hora_pico_moda_miembros"] = int(df_m["hora_pico"].mode().iloc[0])
#         res["_miembros_detalle"] = df_m          # opcional: guardar para auditoría

#     return res

def metricas_cluster(cluster_id, centroide_info, miembros, historico,
                     consumo_mensual_por_medidor=None, min_miembros=1):
    """Calcula métricas del centroide y estadísticos de los miembros reales.
    centroide_info: dict con "z", "mean", "std" (desnormalizar z-score -> kWh)."""
    if len(miembros) < min_miembros:
        return None

    # desnormalizar: z-score -> kWh
    centro = centroide_info["z"] * centroide_info["std"] + centroide_info["mean"]
    centro = np.clip(centro, 0, None)

    cons_cluster = None
    if consumo_mensual_por_medidor:
        cons_cluster = float(np.nanmean(
            [consumo_mensual_por_medidor.get(m, np.nan) for m in miembros]
        ))

    res = metricas_perfil(centro, consumo_mensual=cons_cluster)
    res["cluster_id"] = int(cluster_id)
    res["n_miembros"] = len(miembros)
   
    # --- Métricas por miembro (para detectar dispersión y anomalías) ---
    met_miembros = []
    for m in miembros:
        s = historico[m]
        prof = (s.groupby(s.index.dayofweek * 24 + s.index.hour)
                  .mean().reindex(range(168)).values)
        if np.isnan(prof).any():
            continue
        mm = metricas_perfil(prof, consumo_mensual_por_medidor.get(m) if consumo_mensual_por_medidor else None)
        mm["METER_NO"] = m
        met_miembros.append(mm)

    if met_miembros:
        df_m = pd.DataFrame(met_miembros)
        for k in ["coc_dia_noche", "coc_habil_finde", "factor_carga", "media_kwh"]:
            res[f"{k}_p50_miembros"] = float(df_m[k].median())
            res[f"{k}_iqr_miembros"] = float(df_m[k].quantile(.75) - df_m[k].quantile(.25))
        res["hora_pico_moda_miembros"] = int(df_m["hora_pico"].mode().iloc[0])
        res["_miembros_detalle"] = df_m          # opcional: guardar para auditoría

    return res

def asignar_terciles(tabla_clusters, cortes: tuple[float, float] | None = None):
    """tabla_clusters: DataFrame con una fila por clúster (salida de metricas_cluster).

    cortes: (q33, q66) calculados sobre los medidores (kWh/mes). Si se omiten, se
    calculan sobre las filas de la tabla (solo útil como respaldo: con k=4 clústeres
    los terciles a nivel clúster son poco representativos).
    """
    if tabla_clusters.empty:
        return tabla_clusters.copy()

    df = tabla_clusters.copy()
    # Si no hay consumo_mensual, usar media_kwh del centroide como proxy
    if "consumo_mensual" in df and df["consumo_mensual"].notna().any():
        df = df.dropna(subset=["consumo_mensual"])
        serie = df["consumo_mensual"]
    else:
        serie = df["media_kwh"]
        cortes = None   # los cortes en kWh/mes no aplican a kWh/h

    q1, q2 = cortes if cortes is not None else serie.quantile([1/3, 2/3])
    df["nivel_consumo"] = np.select(
        [serie <= q1, serie <= q2],
        ["bajo", "medio"],
        default="alto",
    )
    return df

def clasificar_perfil_negocio(m):
    """Devuelve (perfil_id, perfil_nombre, recomendacion)."""
    coc_dn = m["coc_dia_noche"]
    hora   = m["hora_pico"]
    fc     = m["factor_carga"]

    # 4) Consumo plano / carga base alta
    if fc >= 0.75:
        return (4, "Consumo Plano / Carga Base Alta",
                "Mantenimiento y eficiencia base: revisar refrigeración, fugas, bancos de condensadores.")

    # 3) Nocturno / Industrial
    if hora >= 21 or hora <= 5:
        return (3, "Consumo Nocturno / Industrial",
                "Optimización tarifaria: tarifas con discriminación horaria y automatización en horas valle.")

    # 1) Trabajador diurno (doble pico: valle al mediodía)
    #    pico en 06–08 o 18–22 y cociente día/noche moderado-bajo
    if hora in range(18, 23) or hora in range(6, 9):
        # distinguir de "hogar permanente" por cociente día/noche
        if coc_dn < 0.8:
            return (1, "Trabajador Diurno (Doble Pico)",
                    "Programación y stand-by: alertar consumo vampiro diurno y usar temporizadores.")

    # 2) Hogar permanente / Oficina diurna (meseta 09–18)
    if 9 <= hora <= 18 and coc_dn >= 0.8:
        return (2, "Hogar Permanente / Oficina Diurna",
                "Autoconsumo solar y climatización eficiente.")

    # Fallback: usar el cociente día/noche
    if coc_dn >= 1.2:
        return (2, "Hogar Permanente / Oficina Diurna",
                "Autoconsumo solar y climatización eficiente.")
    return (1, "Trabajador Diurno (Doble Pico)",
            "Programación y stand-by.")