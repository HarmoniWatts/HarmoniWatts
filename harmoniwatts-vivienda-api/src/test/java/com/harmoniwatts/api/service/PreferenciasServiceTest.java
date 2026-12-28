package com.harmoniwatts.api.service;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import com.harmoniwatts.api.domain.PreferenciaConfort;
import com.harmoniwatts.api.domain.Vivienda;
import com.harmoniwatts.api.events.PreferenciasActualizadas;
import com.harmoniwatts.api.repo.PreferenciaConfortRepository;
import com.harmoniwatts.api.repo.ViviendaRepository;
import com.harmoniwatts.api.web.dto.PreferenciasDtos.PreferenciasRequest;
import java.util.Map;
import java.util.Optional;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.ArgumentCaptor;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.context.ApplicationEventPublisher;
import org.springframework.http.HttpStatus;
import org.springframework.web.server.ResponseStatusException;

@ExtendWith(MockitoExtension.class)
class PreferenciasServiceTest {

  private static final String SUB = "user-123";

  @Mock private PreferenciaConfortRepository preferencias;
  @Mock private ViviendaRepository viviendas;
  @Mock private ApplicationEventPublisher eventos;
  @InjectMocks private PreferenciasService service;

  private static Vivienda vivienda() {
    Vivienda v = new Vivienda();
    v.setId(5L);
    v.setNumeroContrato("73894");
    v.setCodComercializadora("ENERTOTAL");
    return v;
  }

  private static PreferenciaConfort guardada(int balance) {
    PreferenciaConfort p = new PreferenciaConfort(5L);
    p.setBalanceAhorroConfort(balance);
    return p;
  }

  @Test
  void sinFilaDevuelveElValorPorDefecto() {
    when(viviendas.findByIdAndKeycloakUserId(5L, SUB)).thenReturn(Optional.of(vivienda()));
    when(preferencias.findByIdVivienda(5L)).thenReturn(Optional.empty());

    var r = service.get(SUB, 5L);

    assertThat(r.balanceAhorroConfort()).isEqualTo(50);
    assertThat(r.porDefecto()).isTrue();
    assertThat(r.fechaActualizacion()).isNull();
  }

  @Test
  void viviendaAjenaDevuelve404SinGuardar() {
    when(viviendas.findByIdAndKeycloakUserId(5L, SUB)).thenReturn(Optional.empty());

    assertThatThrownBy(() -> service.guardar(SUB, 5L, new PreferenciasRequest(80)))
        .isInstanceOfSatisfying(
            ResponseStatusException.class,
            e -> assertThat(e.getStatusCode()).isEqualTo(HttpStatus.NOT_FOUND));
    verify(preferencias, never()).save(any());
    verify(eventos, never()).publishEvent(any(Object.class));
  }

  @Test
  void laPrimeraVezCreaLaFilaYPublicaElEvento() {
    when(viviendas.findByIdAndKeycloakUserId(5L, SUB)).thenReturn(Optional.of(vivienda()));
    when(preferencias.findByIdVivienda(5L)).thenReturn(Optional.empty());
    when(preferencias.save(any())).thenAnswer(i -> i.getArgument(0));

    var r = service.guardar(SUB, 5L, new PreferenciasRequest(80));

    assertThat(r.balanceAhorroConfort()).isEqualTo(80);
    assertThat(r.porDefecto()).isFalse();
    assertThat(r.fechaActualizacion()).isNotNull();
    ArgumentCaptor<PreferenciasActualizadas> evento =
        ArgumentCaptor.forClass(PreferenciasActualizadas.class);
    verify(eventos).publishEvent(evento.capture());
    assertThat(evento.getValue().payload())
        .containsAllEntriesOf(
            Map.of(
                "id_vivienda", 5L,
                "no_contrato", "73894",
                "cod_retail", "ENERTOTAL",
                "cambio", "balance",
                "balance_ahorro_confort", 80));
  }

  @Test
  void elMismoBalanceNoPublicaOtraVez() {
    when(viviendas.findByIdAndKeycloakUserId(5L, SUB)).thenReturn(Optional.of(vivienda()));
    when(preferencias.findByIdVivienda(5L)).thenReturn(Optional.of(guardada(30)));
    when(preferencias.save(any())).thenAnswer(i -> i.getArgument(0));

    service.guardar(SUB, 5L, new PreferenciasRequest(30));

    verify(preferencias).save(any());
    verify(eventos, never()).publishEvent(any(Object.class));
  }

  @Test
  void internoDevuelve404SiLaViviendaNoExiste() {
    when(viviendas.existsById(9L)).thenReturn(false);

    assertThatThrownBy(() -> service.getInterno(9L))
        .isInstanceOf(ResponseStatusException.class);
  }

  @Test
  void internoDevuelveElBalanceGuardado() {
    when(viviendas.existsById(5L)).thenReturn(true);
    when(preferencias.findByIdVivienda(5L)).thenReturn(Optional.of(guardada(10)));

    assertThat(service.getInterno(5L).balanceAhorroConfort()).isEqualTo(10);
  }
}
