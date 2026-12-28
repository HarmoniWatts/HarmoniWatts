import { Component, DestroyRef, effect, inject, input, output, signal, untracked } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Subscription } from 'rxjs';
import { RecomendacionesService } from './recomendaciones.service';
import type { RecomendacionGuardada } from './recomendaciones-guardadas.util';
import { conDecision, etiquetaEstado, MOTIVOS_RECHAZO, motivoRechazo, ordenar } from './recomendaciones-guardadas.util';
import { cop } from './oportunidades.util';

/** Recomendaciones de hoy: aceptar o rechazar cada una (HAR-35). */
@Component({
  selector: 'app-recomendaciones-hoy',
  standalone: true,
  imports: [FormsModule],
  templateUrl: './recomendaciones-hoy.component.html',
  styleUrl: './recomendaciones-hoy.component.css',
})
export class RecomendacionesHoyComponent {
  private readonly api = inject(RecomendacionesService);

  readonly idVivienda = input.required<number>();
  /** Se emite después de cada decisión guardada (p. ej. para refrescar el ahorro). */
  readonly cambio = output<void>();

  readonly lista = signal<RecomendacionGuardada[]>([]);
  readonly loading = signal(false);
  readonly error = signal<string | null>(null);
  readonly aviso = signal<string | null>(null);
  readonly ocupada = signal<number | null>(null);
  /** Recomendación con el formulario de rechazo abierto. */
  readonly rechazando = signal<number | null>(null);
  motivoElegido = '';
  motivoOtro = '';

  readonly motivos = MOTIVOS_RECHAZO;
  readonly cop = cop;
  readonly etiquetaEstado = etiquetaEstado;

  private sub: Subscription | null = null;

  constructor() {
    effect(() => {
      this.idVivienda();
      untracked(() => this.cargar());
    });
    inject(DestroyRef).onDestroy(() => this.sub?.unsubscribe());
  }

  cargar(): void {
    this.sub?.unsubscribe();
    this.error.set(null);
    this.loading.set(true);
    this.sub = this.api.listar(this.idVivienda()).subscribe({
      next: (l) => {
        this.lista.set(ordenar(l));
        this.loading.set(false);
      },
      error: () => {
        this.error.set('No se pudieron cargar las recomendaciones de hoy.');
        this.loading.set(false);
      },
    });
  }

  aceptar(r: RecomendacionGuardada): void {
    this.ocupada.set(r.id_recomendacion);
    this.api.aceptar(this.idVivienda(), r.id_recomendacion).subscribe({
      next: () => {
        this.aplicar(r.id_recomendacion, 'aplicada', 'aceptar', null);
        this.aviso.set(`Aceptaste usar ${r.nombre_electro ?? 'el electrodoméstico'} a las ${r.hora_inicio_sugerida}.`);
      },
      error: () => this.fallo('No se pudo aceptar la recomendación.'),
    });
  }

  abrirRechazo(r: RecomendacionGuardada): void {
    this.rechazando.set(r.id_recomendacion);
    this.motivoElegido = '';
    this.motivoOtro = '';
  }

  cancelarRechazo(): void {
    this.rechazando.set(null);
  }

  rechazar(r: RecomendacionGuardada): void {
    const motivo = motivoRechazo(this.motivoElegido, this.motivoOtro);
    this.ocupada.set(r.id_recomendacion);
    this.api.rechazar(this.idVivienda(), r.id_recomendacion, motivo).subscribe({
      next: () => {
        this.aplicar(r.id_recomendacion, 'descartada', 'rechazar', motivo);
        this.rechazando.set(null);
        this.aviso.set(`Rechazaste la recomendación de ${r.nombre_electro ?? 'el electrodoméstico'}.`);
      },
      error: () => this.fallo('No se pudo rechazar la recomendación.'),
    });
  }

  private aplicar(id: number, estado: 'aplicada' | 'descartada', decision: 'aceptar' | 'rechazar', motivo: string | null) {
    this.lista.update((l) =>
      ordenar(
        conDecision(l, id, estado, {
          decision,
          fecha_decision: new Date().toISOString(),
          hora_ajustada: null,
          motivo_rechazo: motivo,
        }),
      ),
    );
    this.ocupada.set(null);
    this.error.set(null);
    this.cambio.emit();
  }

  private fallo(mensaje: string): void {
    this.ocupada.set(null);
    this.aviso.set(null);
    this.error.set(mensaje);
  }
}
