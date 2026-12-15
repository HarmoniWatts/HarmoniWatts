package com.harmoniwatts.api.web.dto;

import com.fasterxml.jackson.annotation.JsonFormat;
import com.harmoniwatts.api.domain.BloqueConfort;
import com.harmoniwatts.api.domain.Vivienda;
import jakarta.validation.Valid;
import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotEmpty;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;
import java.time.LocalTime;
import java.util.List;

public final class ConfortDtos {

  private ConfortDtos() {}

  /** Mismo horario repetido en uno o varios días (1 = lunes … 7 = domingo). */
  public record BloqueDto(
      @NotNull BloqueConfort.Tipo tipo,
      @NotEmpty @Size(max = 7) List<@NotNull @Min(1) @Max(7) Integer> dias,
      @NotNull @JsonFormat(pattern = "HH:mm") LocalTime horaInicio,
      @NotNull @JsonFormat(pattern = "HH:mm") LocalTime horaFin) {}

  /** Reemplaza el conjunto completo de bloques de la vivienda. */
  public record ConfortRequest(@NotNull @Size(max = 50) List<@NotNull @Valid BloqueDto> bloques) {}

  public record ConfortResponse(List<BloqueDto> bloques) {}

  /** Lo mínimo de la vivienda para calcular ventanas: sin dirección ni propietario. */
  public record ViviendaTarifariaDto(
      Long id,
      Integer estrato,
      Short idZona,
      String codMercado,
      String numeroContrato,
      String codComercializadora) {

    public static ViviendaTarifariaDto from(Vivienda v) {
      return new ViviendaTarifariaDto(
          v.getId(),
          v.getEstrato(),
          v.getIdZona(),
          v.getCodMercado(),
          v.getNumeroContrato(),
          v.getCodComercializadora());
    }
  }

  /** Entrada del listado interno para optimization-service (HAR-29). */
  public record ViviendaConfortResponse(ViviendaTarifariaDto vivienda, List<BloqueDto> bloques) {}
}
