import { CommonModule } from '@angular/common';
import { CUSTOM_ELEMENTS_SCHEMA, signal } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { of } from 'rxjs';
import { ViviendaContextService } from '../vivienda/vivienda-context.service';
import { TarifasPageComponent } from './tarifas-page.component';
import type { CalendarioTarifasResponse, MesCalendario, TarifaUbicacionResponse } from './tarifas.models';
import { TarifasService } from './tarifas.service';

const MES_VACIO = {
  publicado: false, numero_version: null, versiones: 0, fecha_publicacion: null,
  precio_min: null, precio_max: null, precio_promedio: null, monomia: null, unidad: 'COP/kWh',
};
const PRECIOS = { precio_min: 842.7, precio_max: 861.24, precio_promedio: 852.4, numero_version: 1, versiones: 1 };

function tarifa(es_estimado: boolean): TarifaUbicacionResponse {
  return {
    fecha: '2026-12-13',
    ciudad: { id_zona: 2, cod_mercado: 'CALI', municipio: 'Santiago de Cali', departamento: 'Valle del Cauca', altura: 1018, nombre_mercado: 'EMCALI', operador_red: 'EMCALI' },
    seleccion: { estrato: 3, cs_kwh_mes: 130, cod_tipo_tarifa_solicitado: 'B', cod_tipo_tarifa_aplicado: 'B', cod_nivel: 'N1_1', nota: null },
    tarifa: { id_tarifa: 4, codigo_tarifa: 'CALI_N1_1_B_ENERTOTAL', nombre_tarifa: null, cod_comercializadora: 'ENERTOTAL', cod_mercado: 'CALI', cod_nivel: 'N1_1', cod_tipo_tarifa: 'B', resolucion_regulatoria: null },
    periodo: { id_periodo_tarifario: 1, anio: 2026, mes: 12, fecha_inicio: '2026-12-01', fecha_fin: '2026-12-31', numero_version: 1, estado: es_estimado ? 'BORRADOR' : 'PUBLICADA', fecha_publicacion: es_estimado ? null : '2026-12-01' },
    monomia: { valor: 852.92, unidad: 'COP/kWh', tipo: 'CU' },
    precios: Array.from({ length: 24 }, (_, i) => ({ hora: i + 1, codigo_franja: 'F1', tipo_hora: 'VALLE' as const, precio: 842.7, unidad: 'COP/kWh' })),
    componentes: [],
    es_estimado,
  };
}

function crear(es_estimado: boolean) {
  const meses: MesCalendario[] = Array.from({ length: 12 }, (_, i) => ({ ...MES_VACIO, mes: i + 1 }));
  meses[10] = { ...meses[10], ...PRECIOS, publicado: true };
  meses[11] = { ...meses[11], ...PRECIOS, publicado: !es_estimado, estimado: es_estimado };
  const t = tarifa(es_estimado);
  const cal: CalendarioTarifasResponse = { anio: 2026, ciudad: t.ciudad, seleccion: t.seleccion, codigo_tarifa: t.tarifa.codigo_tarifa, meses };
  TestBed.configureTestingModule({
    imports: [TarifasPageComponent],
    providers: [
      { provide: TarifasService, useValue: { getTarifa: () => of(t), getCalendario: () => of(cal) } },
      { provide: ViviendaContextService, useValue: { ubicacion: signal({ idZona: 2, codMercado: 'CALI', estrato: 3 }) } },
    ],
  });
  // Los componentes hijos tienen sus propias dependencias: aquí solo interesa esta página
  TestBed.overrideComponent(TarifasPageComponent, { set: { imports: [CommonModule], schemas: [CUSTOM_ELEMENTS_SCHEMA] } });
  const fixture = TestBed.createComponent(TarifasPageComponent);
  fixture.detectChanges();
  const el = fixture.nativeElement as HTMLElement;
  return { el, texto: el.textContent ?? '', meses: Array.from(el.querySelectorAll<HTMLButtonElement>('.tf-mes')) };
}

describe('TarifasPageComponent', () => {
  it('avisa que la tarifa es estimada y deja abrir el mes estimado', () => {
    const { texto, meses } = crear(true);

    expect(texto).toContain('Tarifa estimada');
    expect(texto).toContain('aún no está publicada');
    expect(meses[11].disabled).toBe(false);
    expect(meses[11].textContent).toContain('Estimada');
    expect(meses[9].disabled).toBe(true);
    expect(meses[9].textContent).toContain('Sin publicar');
  });

  it('no muestra ningún aviso cuando la tarifa está publicada', () => {
    const { el, texto, meses } = crear(false);

    expect(el.querySelector('.tf-badge-estimada')).toBeNull();
    expect(texto).not.toContain('aún no está publicada');
    expect(meses[11].textContent).toContain('v1');
  });
});
