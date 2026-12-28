import { HttpClient, HttpParams } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import { Observable } from 'rxjs';
import { environment } from '../../../environments/environment';
import type { RecomendacionGuardada } from './recomendaciones-guardadas.util';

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

  /** HAR-35. El motivo es opcional. */
  rechazar(idVivienda: number, idRecomendacion: number, motivo: string | null): Observable<unknown> {
    const params = motivo ? new HttpParams().set('motivo', motivo) : undefined;
    return this.http.post(this.url(idVivienda, `/recomendaciones/${idRecomendacion}/rechazar`), {}, { params });
  }
}
