import { HttpClient } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import { Observable } from 'rxjs';
import { environment } from '../../../environments/environment';
import type { RankingOportunidades } from './oportunidades.util';

/** Ventanas de oportunidad de la vivienda (optimization-service, HAR-29). */
@Injectable({ providedIn: 'root' })
export class OportunidadesService {
  private readonly http = inject(HttpClient);

  get(idVivienda: number): Observable<RankingOportunidades> {
    const base = (environment.optimizationApiBaseUrl ?? '').replace(/\/$/, '');
    return this.http.get<RankingOportunidades>(`${base}/api/v1/optimization/viviendas/${idVivienda}/oportunidades`);
  }
}
