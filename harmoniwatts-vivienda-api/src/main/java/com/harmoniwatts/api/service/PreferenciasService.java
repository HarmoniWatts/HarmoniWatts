package com.harmoniwatts.api.service;

import com.harmoniwatts.api.domain.PreferenciaConfort;
import com.harmoniwatts.api.domain.Vivienda;
import com.harmoniwatts.api.events.PreferenciasActualizadas;
import com.harmoniwatts.api.repo.PreferenciaConfortRepository;
import com.harmoniwatts.api.repo.ViviendaRepository;
import com.harmoniwatts.api.web.dto.PreferenciasDtos.PreferenciasRequest;
import com.harmoniwatts.api.web.dto.PreferenciasDtos.PreferenciasResponse;
import java.time.LocalDateTime;
import java.util.Optional;
import org.springframework.context.ApplicationEventPublisher;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.server.ResponseStatusException;

/** Balance ahorro/confort de la vivienda (HAR-40): 1 = máximo confort … 100 = máximo ahorro. */
@Service
public class PreferenciasService {

  private final PreferenciaConfortRepository preferencias;
  private final ViviendaRepository viviendas;
  private final ApplicationEventPublisher eventos;

  public PreferenciasService(
      PreferenciaConfortRepository preferencias,
      ViviendaRepository viviendas,
      ApplicationEventPublisher eventos) {
    this.preferencias = preferencias;
    this.viviendas = viviendas;
    this.eventos = eventos;
  }

  @Transactional(readOnly = true)
  public PreferenciasResponse get(String keycloakSub, long idVivienda) {
    exigirVivienda(keycloakSub, idVivienda);
    return respuesta(idVivienda, preferencias.findByIdVivienda(idVivienda));
  }

  /** Para el cálculo diario de optimization-service (X-Service-Token). */
  @Transactional(readOnly = true)
  public PreferenciasResponse getInterno(long idVivienda) {
    if (!viviendas.existsById(idVivienda)) {
      throw new ResponseStatusException(HttpStatus.NOT_FOUND);
    }
    return respuesta(idVivienda, preferencias.findByIdVivienda(idVivienda));
  }

  /** Crea la fila la primera vez. Publica preferencias.actualizadas si el balance cambió. */
  @Transactional
  public PreferenciasResponse guardar(String keycloakSub, long idVivienda, PreferenciasRequest req) {
    Vivienda vivienda = exigirVivienda(keycloakSub, idVivienda);
    Optional<PreferenciaConfort> actual = preferencias.findByIdVivienda(idVivienda);
    int balance = req.balanceAhorroConfort();
    boolean cambio =
        actual.map(p -> p.getBalanceAhorroConfort() != balance).orElse(true);
    PreferenciaConfort p = actual.orElseGet(() -> new PreferenciaConfort(idVivienda));
    p.setBalanceAhorroConfort(balance);
    p.setFechaActualizacion(LocalDateTime.now());
    PreferenciaConfort guardada = preferencias.save(p);
    if (cambio) {
      eventos.publishEvent(PreferenciasActualizadas.balance(vivienda, balance));
    }
    return respuesta(idVivienda, Optional.of(guardada));
  }

  private Vivienda exigirVivienda(String keycloakSub, long idVivienda) {
    return viviendas
        .findByIdAndKeycloakUserId(idVivienda, keycloakSub)
        .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND));
  }

  private static PreferenciasResponse respuesta(long idVivienda, Optional<PreferenciaConfort> p) {
    return p.map(
            x ->
                new PreferenciasResponse(
                    idVivienda, x.getBalanceAhorroConfort(), false, x.getFechaActualizacion()))
        .orElseGet(
            () ->
                new PreferenciasResponse(
                    idVivienda, PreferenciaConfort.BALANCE_POR_DEFECTO, true, null));
  }
}
