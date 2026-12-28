import { Component, computed, DestroyRef, effect, inject, input, output, signal, untracked } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Subscription } from 'rxjs';
import { RecomendacionesService } from './recomendaciones.service';
import type { RecomendacionGuardada, SimulacionAjuste } from './recomendaciones-guardadas.util';
import {
  accion,
  conDecision,
  detalleError,
  etiquetaEstado,
  HORAS_DIA,
  mensajeLote,
  MOTIVOS_RECHAZO,
  motivoRechazo,
  ordenar,
  restricciones,
  seleccionPendiente,
} from './recomendaciones-guardadas.util';
import { cop } from './oportunidades.util';

/** Recomendaciones de hoy: aceptar o rechazar cada una (HAR-35), cambiar su hora (HAR-36) o aceptar varias (HAR-37). */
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
  /** Cambia cuando las recomendaciones se recalculan (p. ej. al guardar el balance, HAR-40). */
  readonly version = input(0);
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
  /** Recomendación con el ajuste de hora abierto (HAR-36). */
  readonly ajustando = signal<number | null>(null);
  readonly simulacion = signal<SimulacionAjuste | null>(null);
  readonly simulando = signal(false);
  horaAjuste = '';

  /** HAR-37: recomendaciones marcadas para aceptar en lote. */
  readonly seleccion = signal<ReadonlySet<number>>(new Set());
  readonly pendientes = computed(() => this.lista().filter((r) => r.estado === 'pendiente'));
  readonly idsLote = computed(() => seleccionPendiente(this.lista(), this.seleccion()));
  readonly todasMarcadas = computed(() => {
    const p = this.pendientes();
    return p.length > 0 && p.every((r) => this.seleccion().has(r.id_recomendacion));
  });
  readonly enLote = signal(false);

  readonly horas = HORAS_DIA;
  readonly restricciones = restricciones;

  readonly motivos = MOTIVOS_RECHAZO;
  readonly cop = cop;
  readonly etiquetaEstado = etiquetaEstado;
  readonly accion = accion;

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
    this.error.set(null);
    this.loading.set(true);
    this.sub = this.api.listar(this.idVivienda()).subscribe({
      next: (l) => {
        this.lista.set(ordenar(l));
        this.seleccion.set(new Set());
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

  marcar(id: number, marcada: boolean): void {
    this.seleccion.update((s) => {
      const n = new Set(s);
      if (marcada) n.add(id);
      else n.delete(id);
      return n;
    });
  }

  marcarTodas(marcar: boolean): void {
    this.seleccion.set(new Set(marcar ? this.pendientes().map((r) => r.id_recomendacion) : []));
  }

  aceptarLote(): void {
    const ids = this.idsLote();
    if (!ids.length) return;
    this.enLote.set(true);
    this.ocupada.set(-1);
    this.api.aceptarLote(this.idVivienda(), ids).subscribe({
      next: (res) => {
        let l = this.lista();
        for (const r of res.filter((x) => x.success)) {
          l = conDecision(l, r.id_recomendacion, 'aplicada', {
            decision: 'aceptar',
            fecha_decision: new Date().toISOString(),
            hora_ajustada: null,
            motivo_rechazo: null,
          });
        }
        this.lista.set(ordenar(l));
        this.seleccion.set(new Set());
        this.enLote.set(false);
        this.ocupada.set(null);
        this.error.set(null);
        this.aviso.set(mensajeLote(res));
        this.cambio.emit();
      },
      error: () => {
        this.enLote.set(false);
        this.fallo('No se pudieron aceptar las recomendaciones seleccionadas.');
      },
    });
  }

  abrirAjuste(r: RecomendacionGuardada): void {
    this.rechazando.set(null);
    this.ajustando.set(r.id_recomendacion);
    this.horaAjuste = r.hora_inicio_sugerida;
    this.simular(r);
  }

  cancelarAjuste(): void {
    this.ajustando.set(null);
    this.simulacion.set(null);
  }

  simular(r: RecomendacionGuardada): void {
    this.simulando.set(true);
    this.simulacion.set(null);
    this.api.simular(this.idVivienda(), r.id_recomendacion, this.horaAjuste).subscribe({
      next: (sim) => {
        this.simulacion.set(sim);
        this.simulando.set(false);
      },
      error: (e) => {
        this.simulando.set(false);
        this.error.set(detalleError(e, 'No se pudo calcular el costo a esa hora.'));
      },
    });
  }

  ajustar(r: RecomendacionGuardada): void {
    const hora = this.horaAjuste;
    this.ocupada.set(r.id_recomendacion);
    this.api.ajustar(this.idVivienda(), r.id_recomendacion, hora).subscribe({
      next: () => {
        this.aplicar(r.id_recomendacion, 'aplicada', 'ajustar', null, hora);
        this.cancelarAjuste();
        this.aviso.set(`Aceptaste usar ${r.nombre_electro ?? 'el electrodoméstico'} a las ${hora}.`);
      },
      error: (e) => this.fallo(detalleError(e, 'No se pudo cambiar la hora.')),
    });
  }

  abrirRechazo(r: RecomendacionGuardada): void {
    this.cancelarAjuste();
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

  private aplicar(
    id: number,
    estado: 'aplicada' | 'descartada',
    decision: 'aceptar' | 'rechazar' | 'ajustar',
    motivo: string | null,
    horaAjustada: string | null = null,
  ) {
    this.lista.update((l) =>
      ordenar(
        conDecision(l, id, estado, {
          decision,
          fecha_decision: new Date().toISOString(),
          hora_ajustada: horaAjustada,
          motivo_rechazo: motivo,
        }),
      ),
    );
    this.marcar(id, false);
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
