import { Component, computed, DestroyRef, effect, inject, input, signal, untracked } from '@angular/core';
import { Subscription } from 'rxjs';
import { RecomendacionesService } from './recomendaciones.service';
import type { DecisionHistorial } from './historial.util';
import { ahorroDecision, fechaDecision, preferencias, textoDecision, textoPreferencia } from './historial.util';
import { cop } from './oportunidades.util';

/** Historial de decisiones del usuario y lo que se aprende de ellas (HAR-41). */
@Component({
  selector: 'app-historial-decisiones',
  standalone: true,
  imports: [],
  templateUrl: './historial-decisiones.component.html',
  styleUrl: './recomendaciones-hoy.component.css',
})
export class HistorialDecisionesComponent {
  private readonly api = inject(RecomendacionesService);

  readonly idVivienda = input.required<number>();
  /** Cambia tras cada decisión para volver a cargar el historial. */
  readonly version = input(0);

  readonly historial = signal<DecisionHistorial[]>([]);
  readonly error = signal(false);
  readonly verTodo = signal(false);
  readonly visibles = computed(() => (this.verTodo() ? this.historial() : this.historial().slice(0, 8)));
  readonly aprendido = computed(() => preferencias(this.historial()));

  readonly cop = cop;
  readonly textoDecision = textoDecision;
  readonly fechaDecision = fechaDecision;
  readonly textoPreferencia = textoPreferencia;
  readonly ahorroDecision = ahorroDecision;

  private sub: Subscription | null = null;

  constructor() {
    effect(() => {
      this.idVivienda();
      this.version();
      untracked(() => this.cargar());
    });
    inject(DestroyRef).onDestroy(() => this.sub?.unsubscribe());
  }

  cargar(): void {
    this.sub?.unsubscribe();
    this.sub = this.api.decisiones(this.idVivienda()).subscribe({
      next: (h) => {
        this.historial.set(h);
        this.error.set(false);
      },
      error: () => this.error.set(true),
    });
  }
}
