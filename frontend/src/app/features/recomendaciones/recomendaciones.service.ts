import { HttpClient, HttpParams } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import { Observable } from 'rxjs';
import { environment } from '../../../environments/environment';
import type {
  AhorroAcumulado,
  RecomendacionGuardada,
  ResultadoLote,
  SimulacionAjuste,
} from './recomendaciones-guardadas.util';
import type { DecisionHistorial } from './historial.util';
import type { PeriodosCriticos } from './periodos.util';
import type { PreferenciaBalance } from './balance.util';

/** Recomendaciones guardadas de la vivienda y las decisiones del usuario (optimization-service). */
@Injectable({ providedIn: 'root' })
export class RecomendacionesService {
  private readonly http = inject(HttpClient);

  private url(idVivienda: number, ruta = ''): string {
    const base = (environment.optimizationApiBaseUrl ?? '').replace(/\/$/, '');
    return `${base}/api/v1/optimization/viviendas/${idVivienda}${ruta}`;
  }

  /** Recomendaciones de hoy con su decisión, si la hay (HAR-34). */
  listar(idVivienda: number): Observable<RecomendacionGuardada[]> {
    return this.http.get<RecomendacionGuardada[]>(this.url(idVivienda, '/recomendaciones'));
  }

  /** HAR-35 */
  aceptar(idVivienda: number, idRecomendacion: number): Observable<unknown> {
    return this.http.post(this.url(idVivienda, `/recomendaciones/${idRecomendacion}/aceptar`), {});
  }

  /** HAR-37: acepta varias de una vez; el resultado viene por cada una. */
  aceptarLote(idVivienda: number, ids: number[]): Observable<ResultadoLote[]> {
    return this.http.post<ResultadoLote[]>(this.url(idVivienda, '/recomendaciones/lote/aceptar'), ids);
  }

  /** HAR-35. El motivo es opcional. */
  rechazar(idVivienda: number, idRecomendacion: number, motivo: string | null): Observable<unknown> {
    const params = motivo ? new HttpParams().set('motivo', motivo) : undefined;
    return this.http.post(this.url(idVivienda, `/recomendaciones/${idRecomendacion}/rechazar`), {}, { params });
  }

  /** HAR-40: balance ahorro/confort de la vivienda (50 si no lo ha elegido). */
  preferencia(idVivienda: number): Observable<PreferenciaBalance> {
    return this.http.get<PreferenciaBalance>(this.url(idVivienda, '/preferencia'));
  }

  /** HAR-40: guarda el balance y recalcula las recomendaciones de hoy. */
  guardarPreferencia(idVivienda: number, balance: number): Observable<PreferenciaBalance> {
    return this.http.put<PreferenciaBalance>(this.url(idVivienda, '/preferencia'), { balance });
  }

  /** HAR-30: franjas de hoy con el precio en el 20 % más caro del día. */
  periodosCriticos(idVivienda: number): Observable<PeriodosCriticos> {
    return this.http.get<PeriodosCriticos>(this.url(idVivienda, '/periodos-criticos'));
  }

  /** HAR-41: decisiones de la vivienda, de la más reciente a la más antigua. */
  decisiones(idVivienda: number): Observable<DecisionHistorial[]> {
    return this.http.get<DecisionHistorial[]>(this.url(idVivienda, '/decisiones'));
  }

  /** HAR-18: ahorro acumulado desde la primera decisión. */
  ahorro(idVivienda: number): Observable<AhorroAcumulado> {
    return this.http.get<AhorroAcumulado>(this.url(idVivienda, '/ahorro'));
  }

  /** HAR-36: costo y ahorro del uso si empezara a la hora elegida. */
  simular(idVivienda: number, idRecomendacion: number, hora: string): Observable<SimulacionAjuste> {
    return this.http.get<SimulacionAjuste>(this.url(idVivienda, `/recomendaciones/${idRecomendacion}/simulacion`), {
      params: new HttpParams().set('hora', hora),
    });
  }

  /** HAR-36: acepta la recomendación a otra hora (422 si choca con el confort u otro uso). */
  ajustar(idVivienda: number, idRecomendacion: number, hora: string): Observable<unknown> {
    return this.http.post(this.url(idVivienda, `/recomendaciones/${idRecomendacion}/ajustar`), {}, {
      params: new HttpParams().set('hora', hora),
    });
  }
}
