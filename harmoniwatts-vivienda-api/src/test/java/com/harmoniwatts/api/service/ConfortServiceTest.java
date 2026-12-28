package com.harmoniwatts.api.service;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.lenient;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import com.harmoniwatts.api.domain.BloqueConfort;
import com.harmoniwatts.api.domain.BloqueConfort.Tipo;
import com.harmoniwatts.api.domain.Vivienda;
import com.harmoniwatts.api.events.PreferenciasActualizadas;
import com.harmoniwatts.api.repo.BloqueConfortRepository;
import com.harmoniwatts.api.repo.ViviendaRepository;
import com.harmoniwatts.api.web.dto.ConfortDtos.BloqueDto;
import com.harmoniwatts.api.web.dto.ConfortDtos.ConfortRequest;
import java.time.LocalTime;
import java.util.List;
import java.util.Optional;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.context.ApplicationEventPublisher;
import org.springframework.http.HttpStatus;
import org.springframework.web.server.ResponseStatusException;

@ExtendWith(MockitoExtension.class)
class ConfortServiceTest {

  private static final String SUB = "user-123";
  private static final List<Integer> LABORABLES = List.of(1, 2, 3, 4, 5);

  @Mock private BloqueConfortRepository bloques;
  @Mock private ViviendaRepository viviendas;
  @Mock private ApplicationEventPublisher eventos;
  @InjectMocks private ConfortService service;

  @BeforeEach
  void viviendaPropia() {
    lenient()
        .when(viviendas.findByIdAndKeycloakUserId(5L, SUB))
        .thenReturn(Optional.of(new Vivienda()));
  }

  private static BloqueDto bloque(Tipo tipo, List<Integer> dias, String inicio, String fin) {
    return new BloqueDto(tipo, dias, LocalTime.parse(inicio), LocalTime.parse(fin));
  }

  private void esperaError(HttpStatus status, BloqueDto... bs) {
    assertThatThrownBy(() -> service.replace(SUB, 5L, new ConfortRequest(List.of(bs))))
        .isInstanceOfSatisfying(
            ResponseStatusException.class,
            e -> assertThat(e.getStatusCode()).isEqualTo(status));
    verify(bloques, never()).saveAll(any());
    verify(bloques, never()).deleteAllInBatch(any());
    verify(eventos, never()).publishEvent(any(Object.class));
  }

  @Test
  void listadoParaOptimizacionIncluyeLosBloquesDeCadaVivienda() {
    Vivienda v = new Vivienda();
    v.setEstrato(3);
    v.setIdZona((short) 2);
    v.setCodMercado("CALI");
    when(viviendas.findByIdZonaIsNotNullAndCodMercadoIsNotNullAndEstratoIsNotNullOrderByIdAsc())
        .thenReturn(List.of(v));
    when(bloques.findByIdViviendaOrderByHoraInicioAscDiaSemanaAsc(any()))
        .thenReturn(
            List.of(
                new BloqueConfort(5L, Tipo.FUERA_CASA, 1, LocalTime.of(8, 0), LocalTime.of(17, 0)),
                new BloqueConfort(5L, Tipo.FUERA_CASA, 2, LocalTime.of(8, 0), LocalTime.of(17, 0))));

    var out = service.listarParaOptimizacion();

    assertThat(out).hasSize(1);
    assertThat(out.get(0).vivienda().codMercado()).isEqualTo("CALI");
    assertThat(out.get(0).bloques())
        .containsExactly(bloque(Tipo.FUERA_CASA, List.of(1, 2), "08:00", "17:00"));
  }

  @Test
  void aceptaBloquesContiguosYQueCruzanLaMedianoche() {
    service.replace(
        SUB,
        5L,
        new ConfortRequest(
            List.of(
                bloque(Tipo.NO_INTERRUPCION, List.of(1, 2, 3, 4, 5, 6, 7), "22:00", "06:00"),
                bloque(Tipo.FUERA_CASA, LABORABLES, "06:00", "17:00"))));
    verify(bloques).saveAll(any());
    verify(eventos).publishEvent(any(PreferenciasActualizadas.class));
  }

  @Test
  void rechazaCruceElMismoDiaAunqueSeanDeDistintoTipo() {
    esperaError(
        HttpStatus.CONFLICT,
        bloque(Tipo.NO_INTERRUPCION, LABORABLES, "12:00", "14:00"),
        bloque(Tipo.FUERA_CASA, List.of(3), "13:00", "18:00"));
  }

  @Test
  void rechazaCruceDespuesDeMedianoche() {
    esperaError(
        HttpStatus.CONFLICT,
        bloque(Tipo.NO_INTERRUPCION, List.of(1), "22:00", "06:00"),
        bloque(Tipo.FUERA_CASA, List.of(2), "05:00", "08:00"));
  }

  @Test
  void rechazaCruceDeDomingoALunes() {
    esperaError(
        HttpStatus.CONFLICT,
        bloque(Tipo.NO_INTERRUPCION, List.of(7), "22:00", "06:00"),
        bloque(Tipo.FUERA_CASA, List.of(1), "05:00", "08:00"));
  }

  @Test
  void mismaHoraDeInicioYFinSoloValeParaTodoElDia() {
    esperaError(
        HttpStatus.BAD_REQUEST, bloque(Tipo.NO_INTERRUPCION, LABORABLES, "08:00", "08:00"));
  }

  @Test
  void todoElDiaSeCruzaConCualquierBloqueDeEseDia() {
    esperaError(
        HttpStatus.CONFLICT,
        bloque(Tipo.FUERA_CASA, List.of(6), "00:00", "00:00"),
        bloque(Tipo.NO_INTERRUPCION, List.of(6), "23:00", "23:30"));
  }

  @Test
  void viviendaAjenaDevuelve404() {
    when(viviendas.findByIdAndKeycloakUserId(9L, SUB)).thenReturn(Optional.empty());
    assertThatThrownBy(() -> service.get(SUB, 9L))
        .isInstanceOfSatisfying(
            ResponseStatusException.class,
            e -> assertThat(e.getStatusCode()).isEqualTo(HttpStatus.NOT_FOUND));
  }

  @Test
  void agrupaLosDiasConElMismoHorario() {
    LocalTime ini = LocalTime.of(22, 0);
    LocalTime fin = LocalTime.of(6, 0);
    when(bloques.findByIdViviendaOrderByHoraInicioAscDiaSemanaAsc(5L))
        .thenReturn(
            List.of(
                new BloqueConfort(5L, Tipo.NO_INTERRUPCION, 6, ini, fin),
                new BloqueConfort(5L, Tipo.NO_INTERRUPCION, 7, ini, fin),
                new BloqueConfort(5L, Tipo.FUERA_CASA, 6, ini, fin)));
    assertThat(service.get(SUB, 5L).bloques())
        .containsExactly(
            bloque(Tipo.NO_INTERRUPCION, List.of(6, 7), "22:00", "06:00"),
            bloque(Tipo.FUERA_CASA, List.of(6), "22:00", "06:00"));
  }
}
