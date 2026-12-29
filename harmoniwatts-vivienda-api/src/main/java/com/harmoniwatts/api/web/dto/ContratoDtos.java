package com.harmoniwatts.api.web.dto;

import com.harmoniwatts.api.domain.Cliente;
import com.harmoniwatts.api.domain.Vivienda;
import java.math.BigDecimal;

/** Respuestas de los endpoints internos por contrato (llamadas entre servicios). */
public final class ContratoDtos {

  private ContratoDtos() {}

  /** Contexto de un contrato: cliente, ubicación tarifaria y vivienda asociada (si existe). */
  public record ContratoContextoResponse(
      Long idCliente,
      String noContrato,
      String codComercializadora,
      String codTipoCliente,
      Short estrato,
      String codNivel,
      Short idZona,
      String codMercado,
      BigDecimal csKwhMes,
      Boolean activo,
      Long idVivienda) {

    public static ContratoContextoResponse from(Cliente c, Vivienda v) {
      return new ContratoContextoResponse(
          c.getId(),
          c.getNoContrato(),
          c.getCodComercializadora(),
          c.getCodTipoCliente(),
          c.getEstrato(),
          c.getCodNivel(),
          c.getIdZona(),
          c.getCodMercado(),
          c.getCsKwhMes(),
          c.getActivo(),
          v != null ? v.getId() : null);
    }
  }

  /** Entrada del listado de contratos activos (para el batch de optimization-service). */
  public record ContratoResumenResponse(
      Long idCliente, String noContrato, String codComercializadora, Long idVivienda) {}
}
