"""Lectura de las respuestas de XM y tolerancia a fallos de la caché."""

import pandas as pd

from app.modules.forecast.exog import ExogLoader


def test_parsea_metrica_horaria():
    s = ExogLoader._parsear_xm({'Items': [
        {'Date': '2026-12-02', 'HourlyEntities': [{'Values': {'code': 'Sistema', 'Hour01': '30', 'Hour02': ''}}]},
        {'Date': '2026-12-01', 'HourlyEntities': [{'Values': {'code': 'Sistema', 'Hour01': '10', 'Hour02': '20'}}]},
    ]})
    assert s.to_dict() == {pd.Timestamp('2026-12-01'): 15.0, pd.Timestamp('2026-12-02'): 30.0}


def test_parsea_metrica_diaria():
    s = ExogLoader._parsear_xm({'Items': [{'Date': '2026-12-01', 'DailyEntities': [{'Id': 'Sistema', 'Value': '5.5'}]}]})
    assert s.iloc[0] == 5.5


def test_respuesta_sin_datos():
    assert ExogLoader._parsear_xm({'Items': []}) is None
    assert ExogLoader._parsear_xm(None) is None


def test_sin_cache_en_disco_no_falla(tmp_path, monkeypatch):
    dias = pd.Series(1.0, index=pd.date_range('2026-10-01', '2026-11-30'))
    monkeypatch.setattr(ExogLoader, '_fetch_xm', lambda self, *a: dias)
    monkeypatch.setattr(ExogLoader, '_fetch_trm', staticmethod(lambda *a: dias))
    monkeypatch.setattr(ExogLoader, '_fetch_oni', staticmethod(lambda: dias.resample('MS').mean()))

    def sin_motor(*_a, **_k):
        raise ImportError('pyarrow')

    monkeypatch.setattr(pd.DataFrame, 'to_parquet', sin_motor)
    df = ExogLoader(hist_start=(2026, 10), cache_dir=str(tmp_path / 'c')).load(pd.Timestamp('2026-12-15'))
    assert list(df.index.month) == [10, 11]
