import { HttpClient } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import { map, Observable } from 'rxjs';
import { environment } from '../../../environments/environment';
import type { BloqueConfort } from './confort.util';

/** Preferencias de confort por vivienda (vivienda-api, HAR-4). */
@Injectable({ providedIn: 'root' })
export class ConfortService {
  private readonly http = inject(HttpClient);

  private url(idVivienda: number): string {
    return `${(environment.viviendaApiBaseUrl ?? '').replace(/\/$/, '')}/api/v1/viviendas/${idVivienda}/confort`;
  }

  get(idVivienda: number): Observable<BloqueConfort[]> {
    return this.http.get<{ bloques: BloqueConfort[] }>(this.url(idVivienda)).pipe(map((r) => r.bloques));
  }

  /** Reemplaza todos los bloques de la vivienda. */
  save(idVivienda: number, bloques: BloqueConfort[]): Observable<BloqueConfort[]> {
    return this.http.put<{ bloques: BloqueConfort[] }>(this.url(idVivienda), { bloques }).pipe(map((r) => r.bloques));
  }
}
