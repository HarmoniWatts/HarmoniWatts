import { Component, computed, DestroyRef, effect, inject, signal, untracked } from '@angular/core';
import { RouterLink } from '@angular/router';
import { Subscription } from 'rxjs';
import { ViviendaContextService } from '../vivienda/vivienda-context.service';
import { ViviendaSelectorComponent } from '../vivienda/vivienda-selector.component';
import { OportunidadesService } from './oportunidades.service';
import { RecomendacionesHoyComponent } from './recomendaciones-hoy.component';
import { HistorialDecisionesComponent } from './historial-decisiones.component';
import { PeriodosCriticosComponent } from './periodos-criticos.component';
import { BalanceConfortComponent } from './balance-confort.component';
import { RecomendacionesService } from './recomendaciones.service';
import type { AhorroAcumulado } from './recomendaciones-guardadas.util';
import { resumenAhorro } from './recomendaciones-guardadas.util';
import type { RankingOportunidades } from './oportunidades.util';
import { cop, etiquetaCuando, etiquetaMes, etiquetaVentana, MOTIVO_LABEL } from './oportunidades.util';

/** Recomendaciones de hoy (HAR-35) y ranking de ventanas de oportunidad de la vivienda activa (HAR-29). */
@Component({
  selector: 'app-recomendaciones-page',
  standalone: true,
  imports: [RouterLink, ViviendaSelectorComponent, RecomendacionesHoyComponent, HistorialDecisionesComponent, PeriodosCriticosComponent, BalanceConfortComponent],
  templateUrl: './recomendaciones-page.component.html',
  styleUrl: './recomendaciones-page.component.css',
})
export class RecomendacionesPageComponent {
  private readonly api = inject(OportunidadesService);
  protected readonly ctx = inject(ViviendaContextService);

  private readonly recos = inject(RecomendacionesService);

  readonly ranking = signal<RankingOportunidades | null>(null);
  /** HAR-18: ahorro de las recomendaciones aceptadas o ajustadas. */
  readonly ahorro = signal<AhorroAcumulado | null>(null);
  readonly resumenAhorro = resumenAhorro;
  /** Sube tras cada decisión: el historial (HAR-41) se vuelve a cargar. */
  readonly decisiones = signal(0);
  /** Sube al guardar el balance (HAR-40): las recomendaciones de hoy se recalcularon. */
  readonly recalculos = signal(0);
  readonly loading = signal(false);
  readonly error = signal<string | null>(null);

  readonly motivoLabel = MOTIVO_LABEL;
  readonly cop = cop;
  readonly etiquetaCuando = etiquetaCuando;
  readonly etiquetaMes = etiquetaMes;
  readonly etiquetaVentana = etiquetaVentana;

  private sub: Subscription | null = null;
  private subAhorro: Subscription | null = null;
  private readonly vivienda = computed(() => this.ctx.selected());

  constructor() {
    // Depende de la vivienda completa: si cambia su ciudad o estrato, cambia la tarifa
    effect(() => {
      this.vivienda();
      untracked(() => this.cargar());
    });
    inject(DestroyRef).onDestroy(() => {
      this.sub?.unsubscribe();
      this.subAhorro?.unsubscribe();
    });
  }

  cargar(): void {
    const id = this.vivienda()?.id;
    this.sub?.unsubscribe();
    this.ranking.set(null);
    this.error.set(null);
    this.loading.set(id != null);
    if (id == null) return;
    this.cargarAhorro();
    this.sub = this.api.get(id).subscribe({
      next: (r) => {
        this.ranking.set(r);
        this.loading.set(false);
      },
      error: () => {
        this.error.set('No se pudieron calcular tus recomendaciones.');
        this.loading.set(false);
      },
    });
  }

  onBalance(): void {
    this.recalculos.update((n) => n + 1);
    this.cargar();
  }

  onDecision(): void {
    this.cargarAhorro();
    this.decisiones.update((n) => n + 1);
  }

  /** Tras cada decisión el ahorro acumulado cambia. */
  cargarAhorro(): void {
    const id = this.vivienda()?.id;
    this.subAhorro?.unsubscribe();
    if (id == null) {
      this.ahorro.set(null);
      return;
    }
    // Si falla, el resto de la página sigue funcionando: solo no se muestra el indicador
    this.subAhorro = this.recos.ahorro(id).subscribe({
      next: (a) => this.ahorro.set(a),
      error: () => this.ahorro.set(null),
    });
  }

  reintentarViviendas(): void {
    this.ctx.load(true).subscribe();
  }
}
