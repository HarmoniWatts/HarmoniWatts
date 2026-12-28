package com.harmoniwatts.api.service;

import com.harmoniwatts.api.domain.BloqueConfort;
import com.harmoniwatts.api.domain.Vivienda;
import com.harmoniwatts.api.events.PreferenciasActualizadas;
import com.harmoniwatts.api.repo.BloqueConfortRepository;
import com.harmoniwatts.api.repo.ViviendaRepository;
import com.harmoniwatts.api.web.dto.ConfortDtos.BloqueDto;
import com.harmoniwatts.api.web.dto.ConfortDtos.ConfortRequest;
import com.harmoniwatts.api.web.dto.ConfortDtos.ConfortResponse;
import com.harmoniwatts.api.web.dto.ConfortDtos.ViviendaConfortResponse;
import com.harmoniwatts.api.web.dto.ConfortDtos.ViviendaTarifariaDto;
import java.time.LocalTime;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import org.springframework.context.ApplicationEventPublisher;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.server.ResponseStatusException;

/** Preferencias de confort (HAR-4): bloques de no interrupción y de ausencia por vivienda. */
@Service
public class ConfortService {

  private static final int MINUTOS_DIA = 24 * 60;
  private static final int MINUTOS_SEMANA = 7 * MINUTOS_DIA;

  private final BloqueConfortRepository bloques;
  private final ViviendaRepository viviendas;
  private final ApplicationEventPublisher eventos;

  public ConfortService(
      BloqueConfortRepository bloques,
      ViviendaRepository viviendas,
      ApplicationEventPublisher eventos) {
    this.bloques = bloques;
    this.viviendas = viviendas;
    this.eventos = eventos;
  }

  @Transactional(readOnly = true)
  public ConfortResponse get(String keycloakSub, long idVivienda) {
    exigirVivienda(keycloakSub, idVivienda);
    return respuesta(bloques.findByIdViviendaOrderByHoraInicioAscDiaSemanaAsc(idVivienda));
  }

  /** Viviendas con tarifa conocida y sus bloques, para el cálculo diario de ventanas (HAR-29). */
  @Transactional(readOnly = true)
  public List<ViviendaConfortResponse> listarParaOptimizacion() {
    return viviendas
        .findByIdZonaIsNotNullAndCodMercadoIsNotNullAndEstratoIsNotNullOrderByIdAsc()
        .stream()
        .map(
            v ->
                new ViviendaConfortResponse(
                    ViviendaTarifariaDto.from(v),
                    respuesta(
                            bloques.findByIdViviendaOrderByHoraInicioAscDiaSemanaAsc(v.getId()))
                        .bloques()))
        .toList();
  }

  /**
   * Guarda todo o nada: si dos bloques se cruzan no cambia lo que ya estaba guardado. Publica
   * preferencias.actualizadas para que optimization-service recalcule las ventanas.
   */
  @Transactional
  public ConfortResponse replace(String keycloakSub, long idVivienda, ConfortRequest req) {
    Vivienda vivienda = exigirVivienda(keycloakSub, idVivienda);
    List<BloqueConfort> nuevos = new ArrayList<>();
    for (BloqueDto b : req.bloques()) {
      if (b.horaInicio().equals(b.horaFin()) && !b.horaInicio().equals(LocalTime.MIDNIGHT)) {
        throw new ResponseStatusException(
            HttpStatus.BAD_REQUEST, "La hora de inicio y la de fin no pueden ser iguales");
      }
      b.dias().stream()
          .distinct()
          .sorted()
          .forEach(
              d ->
                  nuevos.add(
                      new BloqueConfort(idVivienda, b.tipo(), d, b.horaInicio(), b.horaFin())));
    }
    validarCruces(nuevos);
    bloques.deleteAllInBatch(bloques.findByIdViviendaOrderByHoraInicioAscDiaSemanaAsc(idVivienda));
    bloques.saveAll(nuevos);
    eventos.publishEvent(PreferenciasActualizadas.confort(vivienda));
    return respuesta(bloques.findByIdViviendaOrderByHoraInicioAscDiaSemanaAsc(idVivienda));
  }

  private Vivienda exigirVivienda(String keycloakSub, long idVivienda) {
    return viviendas
        .findByIdAndKeycloakUserId(idVivienda, keycloakSub)
        .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND));
  }

  private static void validarCruces(List<BloqueConfort> bs) {
    for (int i = 0; i < bs.size(); i++) {
      for (int j = i + 1; j < bs.size(); j++) {
        if (seCruzan(bs.get(i), bs.get(j))) {
          throw new ResponseStatusException(
              HttpStatus.CONFLICT, "Hay bloques que se cruzan en el mismo horario");
        }
      }
    }
  }

  /** Semana circular: un bloque del domingo por la noche puede cruzarse con uno del lunes. */
  static boolean seCruzan(BloqueConfort a, BloqueConfort b) {
    int deAaB = Math.floorMod(inicio(b) - inicio(a), MINUTOS_SEMANA);
    int deBaA = Math.floorMod(inicio(a) - inicio(b), MINUTOS_SEMANA);
    return deAaB < duracion(a) || deBaA < duracion(b);
  }

  private static int inicio(BloqueConfort b) {
    return (b.getDiaSemana() - 1) * MINUTOS_DIA + minutos(b.getHoraInicio());
  }

  private static int duracion(BloqueConfort b) {
    int d = Math.floorMod(minutos(b.getHoraFin()) - minutos(b.getHoraInicio()), MINUTOS_DIA);
    return d == 0 ? MINUTOS_DIA : d;
  }

  private static int minutos(LocalTime t) {
    return t.getHour() * 60 + t.getMinute();
  }

  /** Agrupa los días que comparten tipo y horario. */
  private static ConfortResponse respuesta(List<BloqueConfort> filas) {
    record Clave(BloqueConfort.Tipo tipo, LocalTime inicio, LocalTime fin) {}
    Map<Clave, List<Integer>> grupos = new LinkedHashMap<>();
    for (BloqueConfort f : filas) {
      grupos
          .computeIfAbsent(
              new Clave(f.getTipo(), f.getHoraInicio(), f.getHoraFin()), k -> new ArrayList<>())
          .add(f.getDiaSemana());
    }
    return new ConfortResponse(
        grupos.entrySet().stream()
            .map(
                e ->
                    new BloqueDto(
                        e.getKey().tipo(),
                        e.getValue(),
                        e.getKey().inicio(),
                        e.getKey().fin()))
            .toList());
  }
}
