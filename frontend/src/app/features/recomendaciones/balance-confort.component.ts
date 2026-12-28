import { Component, computed, effect, inject, input, output, signal, untracked } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RecomendacionesService } from './recomendaciones.service';
import { efectoBalance, etiquetaBalance, textoBalance } from './balance.util';

/** Deslizador entre máximo confort y máximo ahorro (HAR-40). */
@Component({
  selector: 'app-balance-confort',
  standalone: true,
  imports: [FormsModule],
  templateUrl: './balance-confort.component.html',
  styleUrl: './balance-confort.component.css',
})
export class BalanceConfortComponent {
  private readonly api = inject(RecomendacionesService);

  readonly idVivienda = input.required<number>();
  /** Se emite cuando el balance se guardó y las recomendaciones de hoy se recalcularon. */
  readonly guardado = output<void>();

  /** Valor guardado y valor del deslizador. */
  readonly guardadoValor = signal<number | null>(null);
  readonly valor = signal(50);
  readonly elegido = signal(false);
  readonly guardando = signal(false);
  readonly mensaje = signal<string | null>(null);
  readonly error = signal<string | null>(null);

  readonly efecto = computed(() => efectoBalance(this.valor()));
  readonly etiqueta = computed(() => etiquetaBalance(this.valor()));
  readonly texto = computed(() => textoBalance(this.efecto()));
  readonly cambiado = computed(() => this.guardadoValor() !== null && this.valor() !== this.guardadoValor());

  constructor() {
    effect(() => {
      const id = this.idVivienda();
      untracked(() => this.cargar(id));
    });
  }

  private cargar(id: number): void {
    this.mensaje.set(null);
    this.error.set(null);
    this.api.preferencia(id).subscribe({
      next: (p) => {
        this.valor.set(p.balance.valor);
        this.guardadoValor.set(p.balance.valor);
        this.elegido.set(p.elegido);
      },
      error: () => this.error.set('No se pudo cargar tu preferencia; se usa el equilibrio por defecto.'),
    });
  }

  guardar(): void {
    this.guardando.set(true);
    this.error.set(null);
    this.api.guardarPreferencia(this.idVivienda(), this.valor()).subscribe({
      next: (p) => {
        this.guardando.set(false);
        this.guardadoValor.set(p.balance.valor);
        this.elegido.set(true);
        this.mensaje.set(
          p.recalculado
            ? `Listo: tus recomendaciones de hoy se ajustaron a «${etiquetaBalance(p.balance.valor).toLowerCase()}».`
            : 'Preferencia guardada; se aplicará en el próximo cálculo de recomendaciones.',
        );
        this.guardado.emit();
      },
      error: () => {
        this.guardando.set(false);
        this.error.set('No se pudo guardar tu preferencia.');
      },
    });
  }
}
