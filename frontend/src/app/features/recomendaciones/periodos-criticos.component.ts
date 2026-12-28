import { Component, computed, DestroyRef, effect, inject, input, signal, untracked } from '@angular/core';
import { Subscription } from 'rxjs';
import { RecomendacionesService } from './recomendaciones.service';
import type { PeriodosCriticos } from './periodos.util';
import { barras, franjaActual, horaColombia, textoFranja, textoSobrecosto } from './periodos.util';
import { cop } from './oportunidades.util';

/** Franjas de hoy con la energía más cara: cuándo evitar consumir (HAR-30). */
@Component({
  selector: 'app-periodos-criticos',
  standalone: true,
  templateUrl: './periodos-criticos.component.html',
  styleUrl: './periodos-criticos.component.css',
})
export class PeriodosCriticosComponent {
  private readonly api = inject(RecomendacionesService);

  readonly idVivienda = input.required<number>();

  readonly datos = signal<PeriodosCriticos | null>(null);
  readonly error = signal(false);
  readonly hora = signal(horaColombia());
  readonly actual = computed(() => franjaActual(this.datos()?.periodos ?? [], this.hora()));
  readonly barras = computed(() => {
    const d = this.datos();
    return d?.precios?.length === 24 ? barras(d.precios, d.periodos) : [];
  });

  readonly cop = cop;
  readonly textoFranja = textoFranja;
  readonly textoSobrecosto = textoSobrecosto;

  private sub: Subscription | null = null;

  constructor() {
    effect(() => {
      this.idVivienda();
      untracked(() => this.cargar());
    });
    // La franja en curso cambia con la hora
    const t = setInterval(() => this.hora.set(horaColombia()), 60_000);
    inject(DestroyRef).onDestroy(() => {
      clearInterval(t);
      this.sub?.unsubscribe();
    });
  }

  cargar(): void {
    this.sub?.unsubscribe();
    this.sub = this.api.periodosCriticos(this.idVivienda()).subscribe({
      next: (d) => {
        this.datos.set(d);
        this.error.set(false);
      },
      error: () => this.error.set(true),
    });
  }
}
