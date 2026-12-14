import { HttpErrorResponse } from '@angular/common/http';
import { Component, computed, DestroyRef, effect, inject, signal, untracked } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { Subscription } from 'rxjs';
import { DIAS_CORTOS, DIAS_LARGOS } from '../electrodomesticos/gestion/estimacion.util';
import { NotificacionesService } from '../notificaciones/notificaciones.service';
import { ViviendaContextService } from '../vivienda/vivienda-context.service';
import { ViviendaSelectorComponent } from '../vivienda/vivienda-selector.component';
import { ConfortService } from './confort.service';
import type { BloqueConfort, TipoBloque } from './confort.util';
import {
  errorBloque,
  esTodoElDia,
  etiquetaDias,
  etiquetaHoras,
  FIN_DE_SEMANA,
  LABORABLES,
  mismosDias,
  TIPO_LABEL,
  TODOS_LOS_DIAS,
} from './confort.util';

const BLOQUE_INICIAL: BloqueConfort = {
  tipo: 'NO_INTERRUPCION',
  dias: LABORABLES,
  horaInicio: '22:00',
  horaFin: '06:00',
};

/** Horarios de no interrupción y de ausencia de la vivienda activa (HAR-4). */
@Component({
  selector: 'app-confort-page',
  standalone: true,
  imports: [FormsModule, RouterLink, ViviendaSelectorComponent],
  templateUrl: './confort-page.component.html',
  styleUrl: './confort-page.component.css',
})
export class ConfortPageComponent {
  private readonly api = inject(ConfortService);
  private readonly notificaciones = inject(NotificacionesService);
  private readonly destroyRef = inject(DestroyRef);
  protected readonly ctx = inject(ViviendaContextService);

  readonly bloques = signal<BloqueConfort[]>([]);
  readonly loading = signal(false);
  readonly saving = signal(false);
  /** Los bloques se leyeron bien: sin esto, guardar podría borrar los que no se ven. */
  readonly cargado = signal(false);
  readonly error = signal<string | null>(null);
  readonly formError = signal<string | null>(null);
  readonly ok = signal<string | null>(null);

  readonly form = signal<BloqueConfort>({ ...BLOQUE_INICIAL });
  /** Posición del bloque en edición; null = se está creando uno nuevo. */
  readonly editando = signal<number | null>(null);
  readonly todoElDia = computed(() => esTodoElDia(this.form()));
  readonly bloqueado = computed(() => this.loading() || this.saving() || !this.cargado());

  readonly tipos: { valor: TipoBloque; titulo: string; detalle: string }[] = [
    {
      valor: 'NO_INTERRUPCION',
      titulo: TIPO_LABEL.NO_INTERRUPCION,
      detalle: 'No recibes notificaciones ni te proponemos usar aparatos. Por ejemplo, al dormir.',
    },
    {
      valor: 'FUERA_CASA',
      titulo: TIPO_LABEL.FUERA_CASA,
      detalle: 'Solo te avisamos si el consumo es alto. No te proponemos tareas en casa.',
    },
  ];
  readonly atajos = [
    { label: 'Lunes a viernes', dias: LABORABLES },
    { label: 'Fin de semana', dias: FIN_DE_SEMANA },
    { label: 'Todos', dias: TODOS_LOS_DIAS },
  ];
  readonly diasCortos = DIAS_CORTOS;
  readonly diasLargos = DIAS_LARGOS;
  readonly tipoLabel = TIPO_LABEL;
  readonly etiquetaDias = etiquetaDias;
  readonly etiquetaHoras = etiquetaHoras;
  readonly mismosDias = mismosDias;

  private cargaSub: Subscription | null = null;
  private readonly idVivienda = computed(() => this.ctx.selected()?.id ?? null);

  constructor() {
    effect(() => {
      const id = this.idVivienda();
      untracked(() => this.cargar(id));
    });
    this.destroyRef.onDestroy(() => this.cargaSub?.unsubscribe());
  }

  cargar(id = this.idVivienda()): void {
    this.cargaSub?.unsubscribe();
    this.bloques.set([]);
    this.cargado.set(false);
    this.error.set(null);
    this.ok.set(null);
    this.limpiarForm();
    this.loading.set(id != null);
    if (id == null) return;
    this.cargaSub = this.api.get(id).subscribe({
      next: (bs) => {
        this.bloques.set(bs);
        this.cargado.set(true);
        this.loading.set(false);
      },
      error: () => {
        this.error.set('No se pudieron cargar tus horarios de confort.');
        this.loading.set(false);
      },
    });
  }

  reintentarViviendas(): void {
    this.ctx.load(true).subscribe();
  }

  cambiar(p: Partial<BloqueConfort>): void {
    this.form.update((f) => ({ ...f, ...p }));
    this.formError.set(null);
    this.ok.set(null);
  }

  alternarDia(d: number): void {
    const dias = this.form().dias;
    this.cambiar({ dias: dias.includes(d) ? dias.filter((x) => x !== d) : [...dias, d].sort((a, b) => a - b) });
  }

  alternarTodoElDia(si: boolean): void {
    this.cambiar(si ? { horaInicio: '00:00', horaFin: '00:00' } : { horaInicio: '08:00', horaFin: '17:00' });
  }

  editar(i: number): void {
    this.editando.set(i);
    this.form.set({ ...this.bloques()[i]! });
    this.formError.set(null);
    this.ok.set(null);
  }

  limpiarForm(): void {
    this.editando.set(null);
    this.form.set({ ...BLOQUE_INICIAL });
    this.formError.set(null);
  }

  guardar(): void {
    const i = this.editando();
    const otros = this.bloques().filter((_, j) => j !== i);
    const error = errorBloque(this.form(), otros);
    if (error) {
      this.formError.set(error);
      return;
    }
    this.enviar([...otros, this.form()], i == null ? 'Horario agregado.' : 'Cambios guardados.');
  }

  eliminar(i: number): void {
    const b = this.bloques()[i]!;
    const detalle = `${etiquetaDias(b.dias).toLowerCase()}, ${etiquetaHoras(b).toLowerCase()}`;
    if (!confirm(`¿Eliminar «${TIPO_LABEL[b.tipo]}», ${detalle}?`)) return;
    this.enviar(
      this.bloques().filter((_, j) => j !== i),
      'Horario eliminado.',
    );
  }

  private enviar(bloques: BloqueConfort[], mensaje: string): void {
    const id = this.idVivienda();
    if (id == null || this.bloqueado()) return;
    this.saving.set(true);
    this.formError.set(null);
    this.ok.set(null);
    this.api
      .save(id, bloques)
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe({
        next: (guardados) => {
          this.saving.set(false);
          // Las notificaciones aplican el cambio enseguida, sin esperar al próximo refresco
          this.notificaciones.recargar();
          if (id !== this.idVivienda()) return;
          this.bloques.set(guardados);
          this.limpiarForm();
          this.ok.set(mensaje);
        },
        error: (e: HttpErrorResponse) => {
          this.saving.set(false);
          this.formError.set(
            e.status === 409
              ? 'Ese horario se cruza con otro ya guardado. Actualiza la página y revisa tus horarios.'
              : 'No se pudo guardar. Inténtalo de nuevo.',
          );
        },
      });
  }
}
