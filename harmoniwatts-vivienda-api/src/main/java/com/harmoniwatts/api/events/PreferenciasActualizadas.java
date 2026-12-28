package com.harmoniwatts.api.events;

import com.harmoniwatts.api.domain.Vivienda;
import java.util.LinkedHashMap;
import java.util.Map;

/**
 * Cambió algo que optimization-service usa para calcular las ventanas de la vivienda: el balance
 * ahorro/confort (HAR-40) o los bloques de confort (HAR-4). Se publica en RabbitMQ con la clave
 * {@value #ROUTING_KEY} solo si la transacción se confirma.
 */
public record PreferenciasActualizadas(
    Long idVivienda, String noContrato, String codComercializadora, Cambio cambio, Integer balance) {

  public static final String ROUTING_KEY = "preferencias.actualizadas";

  public enum Cambio {
    BALANCE,
    CONFORT
  }

  public static PreferenciasActualizadas balance(Vivienda v, int balance) {
    return new PreferenciasActualizadas(
        v.getId(), v.getNumeroContrato(), v.getCodComercializadora(), Cambio.BALANCE, balance);
  }

  public static PreferenciasActualizadas confort(Vivienda v) {
    return new PreferenciasActualizadas(
        v.getId(), v.getNumeroContrato(), v.getCodComercializadora(), Cambio.CONFORT, null);
  }

  /** Cuerpo del mensaje, en snake_case como los demás eventos de HarmoniWatts. */
  public Map<String, Object> payload() {
    Map<String, Object> p = new LinkedHashMap<>();
    p.put("id_vivienda", idVivienda);
    p.put("no_contrato", noContrato);
    p.put("cod_retail", codComercializadora);
    p.put("cambio", cambio.name().toLowerCase());
    if (balance != null) {
      p.put("balance_ahorro_confort", balance);
    }
    return p;
  }
}
