package com.harmoniwatts.api.web.dto;

import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotNull;
import java.time.LocalDateTime;

public final class PreferenciasDtos {

  private PreferenciasDtos() {}

  /** 1 = máximo confort … 100 = máximo ahorro. */
  public record PreferenciasRequest(@NotNull @Min(1) @Max(100) Integer balanceAhorroConfort) {}

  /**
   * porDefecto = la vivienda nunca guardó su balance y se usa el valor por defecto (50);
   * fechaActualizacion es null en ese caso.
   */
  public record PreferenciasResponse(
      Long idVivienda,
      int balanceAhorroConfort,
      boolean porDefecto,
      LocalDateTime fechaActualizacion) {}
}
